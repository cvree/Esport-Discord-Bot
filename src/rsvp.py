"""Guild event RSVP posts and restart-safe, opt-in DOLPHIN reminders."""

from datetime import datetime
import logging
import sqlite3

import discord

from src.lfg import cleaned
from src.model import GUILD, PRIVATE

CHANNEL = "event-announcements"
CHECK = "✅"
HOUR = 3600
HOST_ROLES = PRIVATE["event"] | {"esports-staff"}


def event_timestamp(value, now):
    try:
        start = datetime.fromisoformat(value.strip())
        if start.tzinfo is not None:
            timestamp = int(start.timestamp())
            if now < timestamp <= now + 90 * 86400:
                return timestamp
    except (ValueError, OverflowError, OSError):
        pass
    raise ValueError("Enter a time within 90 days with a UTC offset, e.g. 2027-02-01T19:30-08:00.")


async def create(bot, interaction, title, starts):
    if (interaction.guild_id != int(GUILD) or
            not ({role.id for role in interaction.user.roles}
                 & {bot.role_ids.get(key) for key in HOST_ROLES})
            and interaction.user.id != interaction.guild.owner_id):
        raise ValueError("Officers, Esports Staff and event coordinators can post RSVPs.")
    title = cleaned(title, 100, required=True)
    starts = event_timestamp(starts, int(bot.store.clock()))
    await interaction.response.defer(ephemeral=True, thinking=True)
    channel = await bot.mapped_channel(CHANNEL)
    if not isinstance(channel, discord.TextChannel) or channel.name != CHANNEL:
        raise ValueError("RSVPs require the verified #event-announcements channel.")
    card = discord.Embed(title=title, color=0x14806F,
                         description=f"<t:{starts}:F> · <t:{starts}:R>\n\n"
                                     f"React with {CHECK} to RSVP and receive a DM about an hour before. "
                                     "Remove your reaction to opt out.")
    post = await channel.send(embed=card)
    try:
        await post.add_reaction(CHECK)
        with bot.store.connect() as db:
            db.execute("INSERT INTO rsvp_events VALUES (?, ?, ?)", (post.id, title, starts))
    except (discord.HTTPException, OSError, RuntimeError, sqlite3.Error):
        await post.delete()
        raise
    await interaction.followup.send(f"RSVP posted in {channel.mention}.", ephemeral=True)


async def send_due(bot):
    store = bot.store
    now = int(store.clock())
    with store.connect() as db:
        db.execute("DELETE FROM rsvp_events WHERE starts <= ?", (now,))
        events = db.execute("SELECT * FROM rsvp_events WHERE starts <= ?", (now + HOUR,)).fetchall()
    if not events:
        return
    channel = await bot.mapped_channel(CHANNEL)
    if not isinstance(channel, discord.TextChannel) or channel.name != CHANNEL:
        raise ValueError("RSVPs require the verified #event-announcements channel.")
    for event in events:
        try:
            post = await channel.fetch_message(event["message"])
        except discord.NotFound:
            with store.connect() as db:
                db.execute("DELETE FROM rsvp_events WHERE message = ?", (event["message"],))
            continue
        if post.author.id != bot.user.id:
            continue
        check = discord.utils.get(post.reactions, emoji=CHECK)
        if check is None:
            continue
        async for user in check.users(type=discord.ReactionType.normal):
            if user.bot:
                continue
            remaining = event["starts"] - int(store.clock())
            if remaining <= 0:
                break
            # Claim atomically before sending so reconnects and overlapping processes cannot duplicate a DM.
            with store.connect() as db:
                claimed = db.execute("INSERT OR IGNORE INTO rsvp_reminders VALUES (?, ?)",
                                     (post.id, user.id)).rowcount
            if not claimed:
                continue
            title = discord.utils.escape_markdown(event["title"])
            when = "starts in about one hour" if remaining >= 3540 else f"starts <t:{event['starts']}:R>"
            try:
                await user.send(f"CSUCI Esports reminder · **{title}** {when}.\n{post.jump_url}",
                                allowed_mentions=discord.AllowedMentions.none())
            except discord.Forbidden:
                continue
            except discord.HTTPException as error:
                logging.getLogger("dolphin").warning("RSVP reminder returned HTTP %s.", error.status)
