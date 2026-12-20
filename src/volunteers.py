"""Private officer applications and suggestions from the guild role picker."""

import asyncio
import logging
import re
import sqlite3

import discord

from src.model import GUILD, PRIVATE

ALERTS = "club-help-alerts"
PICKER = "pick-your-roles"
INTERESTS = {
    "help-artist": ("Artist", "🎨"),
    "help-editor": ("Editor", "✂️"),
    "help-content": ("Content Creator", "🎬"),
    "help-events": ("Event Coordination", "📋"),
    "help-broadcast": ("Broadcast & Casting", "🎙️"),
    "help-outreach": ("Outreach", "🤝"),
}
PROMPTS = {
    "officer": ("Officer interest", "What would you like to help lead, and when are you available?"),
    "suggestion": ("Suggestion", "What would you change or add to the club?"),
}
INVITE = re.compile(r"(?:discord\.gg/|discord(?:app)?\.com/invite/)", re.I)
LOG = logging.getLogger("dolphin")


class VolunteerPrompts(discord.ui.View):
    def __init__(self, bot):
        super().__init__(timeout=None)
        self.bot = bot
        self.lock = asyncio.Lock()

    @property
    def enabled(self):
        return (ALERTS in self.bot.channel_ids
                and INTERESTS.keys() <= self.bot.role_ids.keys())

    async def officer_channel(self):
        channel = await self.bot.fetch_channel(self.bot.channel_ids[ALERTS])
        allowed = {self.bot.role_ids.get(key) for key in PRIVATE[ALERTS]} | {self.bot.user.id}
        if (not isinstance(channel, discord.TextChannel) or channel.name != ALERTS
                or channel.guild.id != int(GUILD)
                or channel.overwrites_for(channel.guild.default_role).view_channel is not False
                or any(entry.view_channel and target.id not in allowed
                       for target, entry in channel.overwrites.items())):
            raise ValueError("Officer alerts are unavailable. Please open a ticket in #get-help.")
        return channel

    async def prompt(self, interaction, kind):
        if (not self.enabled or interaction.guild_id != int(GUILD)
                or interaction.channel_id != self.bot.channel_ids.get(PICKER)
                or interaction.user.bot or getattr(interaction.user, "pending", False)):
            await interaction.response.send_message("Open #get-help for assistance.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        if self.bot.store.cooldown((f"club-help:{interaction.user.id}", 30)):
            await interaction.followup.send("Check your DMs for your prompt, or try again in 30 seconds.",
                                            ephemeral=True)
            return
        try:
            await self.officer_channel()
            title, question = PROMPTS[kind]
            async with self.lock:
                dm = await interaction.user.send(
                    f"**{title} · CSUCI Esports**\n{question}\n\n"
                    "Use Discord’s **Reply** on this message within 24 hours. Sending a reply shares that "
                    "message with CSUCI Esports officers. Leave out student IDs, private invites, and attachments.",
                    allowed_mentions=discord.AllowedMentions.none())
                now = int(self.bot.store.clock())
                with self.bot.store.connect() as db:
                    db.execute("DELETE FROM volunteer_prompts WHERE expires <= ?", (now,))
                    db.execute("INSERT OR REPLACE INTO volunteer_prompts VALUES (?, ?, ?, ?)",
                               (interaction.user.id, dm.id, kind, now + 86400))
        except (discord.DiscordException, KeyError, ValueError, sqlite3.Error) as error:
            LOG.warning("Club help prompt could not start (%s).", type(error).__name__)
            await interaction.followup.send("I couldn’t open your prompt. Check your DM settings or use #get-help.",
                                            ephemeral=True)
            return
        await interaction.followup.send("Check your DMs and reply directly to DOLPHIN’s prompt.", ephemeral=True)

    @discord.ui.button(label="Officer interest", style=discord.ButtonStyle.primary, custom_id="csuci:help:officer")
    async def officer(self, interaction, button):
        await self.prompt(interaction, "officer")

    @discord.ui.button(label="Suggestion", style=discord.ButtonStyle.secondary, custom_id="csuci:help:suggestion")
    async def suggestion(self, interaction, button):
        await self.prompt(interaction, "suggestion")

    async def receive(self, message):
        if not self.enabled or message.guild is not None or message.author.bot or message.reference is None:
            return
        async with self.lock:
            with self.bot.store.connect() as db:
                row = db.execute("SELECT kind FROM volunteer_prompts "
                                 "WHERE member = ? AND prompt = ? AND expires > ?",
                                 (message.author.id, message.reference.message_id,
                                  int(self.bot.store.clock()))).fetchone()
            if row is None:
                return
            response = message.content.strip()
            no_mentions = discord.AllowedMentions.none()
            if (not response or len(response) > 1500 or message.attachments or INVITE.search(response)):
                await message.channel.send("Please reply to the original prompt with 1–1500 characters of text "
                                           "and leave out attachments and private invites.", allowed_mentions=no_mentions)
                return
            guild = self.bot.get_guild(int(GUILD))
            if guild is None:
                return
            member = await guild.fetch_member(message.author.id)
            if getattr(member, "pending", False):
                return
            destination = await self.officer_channel()
            note = discord.Embed(title=PROMPTS[row["kind"]][0],
                                 description=f"From <@{message.author.id}>\n\n{response}", color=0x168EFF)
            await destination.send(embed=note, nonce=str(message.id), allowed_mentions=no_mentions)
            with self.bot.store.connect() as db:
                db.execute("DELETE FROM volunteer_prompts WHERE member = ? AND prompt = ?",
                           (message.author.id, message.reference.message_id))
            await message.channel.send("Your reply was sent to the officers.", allowed_mentions=no_mentions)
