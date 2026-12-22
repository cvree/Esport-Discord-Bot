"""Round-robin content assignments for the private media planning channel."""

import asyncio
import hashlib
import json
import sqlite3

import discord

from src.model import GUILD, PRIVATE


CHANNEL = "media-planning"
JOIN = "🎬"
QUIET = discord.AllowedMentions.none()


def staff(bot, member):
    roles = {bot.role_ids.get(key) for key in PRIVATE["media"] | {"esports-staff"}}
    return member.id == member.guild.owner_id or any(role.id in roles for role in member.roles)


def lineup(queue, active, current, due, now, days):
    """Preserve waiting order, append newcomers, and give the outgoing producer the last slot."""
    waiting = [member for member in queue if member in active and member != current]
    waiting.extend(sorted(active.difference(waiting, {current})))
    if current in active and now < due:
        return waiting, current, due
    if current in active:
        waiting.append(current)
    if not waiting:
        return [], None, 0
    return waiting[1:], waiting[0], now + days * 86400


def panel_text(days, queue=(), current=None, due=0):
    turn = "Waiting for the first volunteer."
    if current:
        turn = f"**On content:** <@{current}> · handoff <t:{due}:R>"
    waiting = " → ".join(f"<@{member}>" for member in queue[:30]) or "Open"
    if len(queue) > 30:
        waiting += f" (+{len(queue) - 30} more)"
    return (f"**Media content rotation** · {days}-day turns\n"
            f"React {JOIN} here to join. Remove it to leave.\n\n{turn}\n**Up next:** {waiting}")


class MediaRotation:
    def __init__(self, bot):
        self.bot = bot
        self.lock = asyncio.Lock()

    def active(self):
        with self.bot.store.connect() as db:
            return db.execute("SELECT * FROM media_rotation WHERE id=1").fetchone()

    def forget(self, message):
        with self.bot.store.connect() as db:
            db.execute("DELETE FROM media_rotation WHERE message=?", (message,))

    async def channel(self):
        ch = await self.bot.mapped_channel(CHANNEL)
        if (not isinstance(ch, discord.TextChannel) or ch.name != CHANNEL
                or ch.guild.id != int(GUILD) or ch.permissions_for(ch.guild.default_role).view_channel):
            raise ValueError("Media rotation requires the private #media-planning channel.")
        return ch

    async def manage(self, interaction, action, days):
        if (interaction.guild_id != int(GUILD) or interaction.channel_id != self.bot.channel_ids.get(CHANNEL)
                or not staff(self.bot, interaction.user)):
            raise ValueError("Media staff can manage the rotation in #media-planning.")
        await interaction.response.defer(ephemeral=True, thinking=True)
        async with self.lock:
            channel = await self.channel()
            row = self.active()
            if action == "stop" and row:
                try:
                    await channel.get_partial_message(row["message"]).delete()
                except discord.NotFound:
                    pass
                self.forget(row["message"])
                answer = "Rotation stopped. Signups are closed."
            elif row:
                answer = f"Current rotation: {channel.get_partial_message(row['message']).jump_url}"
            elif action == "start":
                post = await channel.send(panel_text(days), allowed_mentions=QUIET)
                try:
                    await post.add_reaction(JOIN)
                    with self.bot.store.connect() as db:
                        db.execute("INSERT INTO media_rotation(id,message,days) VALUES (1,?,?)", (post.id, days))
                except (discord.HTTPException, sqlite3.Error):
                    await post.delete()
                    raise
                answer = f"Rotation opened: {post.jump_url}"
            else:
                answer = "There is no active media rotation."
        await interaction.followup.send(answer, ephemeral=True)

    async def refresh(self):
        async with self.lock:
            row = self.active()
            if not row:
                return
            channel = await self.channel()
            try:
                post = await channel.fetch_message(row["message"])
            except discord.NotFound:
                self.forget(row["message"])
                return
            if post.author.id != self.bot.user.id:
                self.forget(post.id)
                return
            reaction = discord.utils.get(post.reactions, emoji=JOIN)
            if reaction is None:
                await post.add_reaction(JOIN)
            active = set()
            if reaction:
                async for user in reaction.users(type=discord.ReactionType.normal):
                    if not user.bot:
                        active.add(user.id)
            now = int(self.bot.store.clock())
            old_queue = json.loads(row["queue"])
            # Confirm access when someone joins and before assigning a turn. The guild
            # member cache is incomplete because this bot uses unprivileged intents.
            checked = set()
            async def eligible(member_id):
                try:
                    member = await channel.guild.fetch_member(member_id)
                except discord.NotFound:
                    return False
                return staff(self.bot, member) and channel.permissions_for(member).view_channel

            for member_id in active.difference(old_queue):
                if await eligible(member_id):
                    checked.add(member_id)
                else:
                    active.discard(member_id)
            while True:
                queue, current, due = lineup(old_queue, active, row["current"], row["due"], now, row["days"])
                if current is None or current in checked or await eligible(current):
                    break
                active.discard(current)
            changed = (current, due) != (row["current"], row["due"])
            pending = bool(current and (changed or row["pending"]))
            if queue != old_queue or changed:
                with self.bot.store.connect() as db:
                    saved = db.execute("UPDATE media_rotation SET queue=?, current=?, due=?, pending=?, revision=revision+1 "
                                       "WHERE message=? AND revision=?",
                                       (json.dumps(queue), current, due, pending, post.id, row["revision"])).rowcount
                if not saved:
                    return
            if pending:
                await channel.send(f"<@{current}>, it’s your turn to plan and post the next piece of club content. "
                                   f"Share your draft here before <t:{due}:F>.\n{post.jump_url}",
                                   allowed_mentions=discord.AllowedMentions(users=[discord.Object(current)],
                                                                           roles=False, everyone=False),
                                   nonce=hashlib.blake2s(f"{post.id}:{current}:{due}".encode(), digest_size=10).hexdigest())
                with self.bot.store.connect() as db:
                    db.execute("UPDATE media_rotation SET pending=0 WHERE message=? AND current=? AND due=?",
                               (post.id, current, due))
            text = panel_text(row["days"], queue, current, due)
            if post.content != text:
                await post.edit(content=text, allowed_mentions=QUIET)
