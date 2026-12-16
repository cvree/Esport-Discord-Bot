"""Private Discord support threads in the verified staging server."""

import asyncio
import hashlib
import logging
import sqlite3

import discord

from src.model import GUILD, TICKET_BOT, TICKET_STAFF


NO_MENTIONS = discord.AllowedMentions.none()
OPEN = "csuci:ticket:open"
CLOSE = "csuci:ticket:close"
PANEL = "**Get help from Esports Staff**"
INTRO = "**Private support ticket**"


def ticket_name(user_id):
    label = hashlib.sha256(str(user_id).encode()).hexdigest()[:16]
    return f"help-{label}"


class TicketButton(discord.ui.View):
    def __init__(self, desk, *, opening):
        super().__init__(timeout=None)
        button = discord.ui.Button(label="Open Ticket" if opening else "Close Ticket",
                                   emoji="🎫" if opening else "🔒",
                                   style=discord.ButtonStyle.primary if opening else discord.ButtonStyle.secondary,
                                   custom_id=OPEN if opening else CLOSE)
        button.callback = desk.open if opening else desk.ask_to_close
        self.add_item(button)


class ConfirmClose(discord.ui.View):
    def __init__(self, desk, requester, thread_id):
        super().__init__(timeout=60)
        self.desk, self.requester, self.thread_id = desk, requester, thread_id

    @discord.ui.button(label="Confirm close", style=discord.ButtonStyle.danger)
    async def confirm(self, interaction, button):
        if interaction.user.id != self.requester or interaction.channel_id != self.thread_id:
            await interaction.response.send_message("Use the Close Ticket button in your own ticket.", ephemeral=True)
            return
        await self.desk.close(interaction)
        self.stop()


class TicketDesk:
    def __init__(self, bot):
        self.bot = bot
        self.lock = asyncio.Lock()
        self.panel_ready = False
        self.open_button = TicketButton(self, opening=True)
        self.close_button = TicketButton(self, opening=False)

    async def publish_panel(self):
        if self.panel_ready or "get-help" not in self.bot.channel_ids:
            return
        async with self.lock:
            if self.panel_ready:
                return
            channel = await self.bot.mapped_channel("get-help")
            if not isinstance(channel, discord.TextChannel):
                return
            direct = channel.overwrites_for(channel.guild.me)
            if direct.pair()[0].value & TICKET_BOT != TICKET_BOT:
                return
            async for message in channel.history(limit=100):
                if message.author.id == self.bot.user.id and message.content.startswith(PANEL):
                    self.panel_ready = True
                    return
            report = self.bot.channel_ids["report-a-problem"]
            await channel.send(f"{PANEL}\nClick **Open Ticket** to start a private conversation. "
                               f"If DOLPHIN is offline, use <#{report}>.",
                               allowed_mentions=NO_MENTIONS, view=self.open_button)
            self.panel_ready = True

    def is_ticket(self, thread):
        return (isinstance(thread, discord.Thread) and thread.guild.id == int(GUILD)
                and thread.is_private() and thread.parent_id == self.bot.channel_ids.get("get-help")
                and thread.owner_id == self.bot.user.id and thread.name.startswith("help-"))

    def can_close(self, interaction):
        thread = interaction.channel
        if interaction.guild_id != int(GUILD) or not self.is_ticket(thread):
            return False
        user = interaction.user
        if thread.name == ticket_name(user.id):
            return True
        allowed = {self.bot.role_ids.get(key) for key in TICKET_STAFF}
        return isinstance(user, discord.Member) and (
            user.guild_permissions.administrator or any(role.id in allowed for role in user.roles))

    async def open(self, interaction):
        if (interaction.guild_id != int(GUILD) or interaction.channel_id != self.bot.channel_ids.get("get-help")
                or not interaction.message or interaction.message.author.id != self.bot.user.id
                or not interaction.message.content.startswith(PANEL) or interaction.user.bot):
            await interaction.response.send_message("Open a ticket in #get-help.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            async with self.lock:
                thread = await self.get_or_open(interaction)
            reply = f"Your private ticket is ready in {thread.mention}."
        except ValueError as error:
            reply = str(error)
        except (discord.DiscordException, sqlite3.Error, OSError, RuntimeError) as error:
            logging.getLogger("dolphin").warning("Ticket open failed (%s)", type(error).__name__)
            reply = "DOLPHIN couldn’t open a ticket. Use #report-a-problem to contact staff."
        await interaction.followup.send(reply, ephemeral=True, allowed_mentions=NO_MENTIONS)

    async def get_or_open(self, interaction):
        user = interaction.user
        name = ticket_name(user.id)
        store = self.bot.store
        previous = store.ticket(user.id)
        thread = None
        if previous:
            try:
                thread = await self.bot.fetch_channel(previous)
            except discord.NotFound:
                store.forget_ticket(previous)
            if thread and (not self.is_ticket(thread) or thread.name != name or thread.locked):
                store.forget_ticket(previous)
                thread = None
        if not thread:
            thread = next((candidate for candidate in await interaction.guild.active_threads()
                           if self.is_ticket(candidate) and candidate.name == name and not candidate.locked), None)
        if not thread:
            if store.cooldown((f"support-open:{user.id}", 60)):
                raise ValueError("Please wait a minute before opening another ticket.")
            thread = await interaction.channel.create_thread(name=name, type=discord.ChannelType.private_thread,
                                                              invitable=False, auto_archive_duration=1440,
                                                              reason="CSUCI private support ticket")
        store.remember_ticket(user.id, thread.id)
        if thread.archived:
            await thread.edit(archived=False, reason="Requester reopened the active support ticket")
        await thread.add_user(user)
        async for message in thread.history(limit=1, oldest_first=True):
            if message.author.id == self.bot.user.id and message.content.startswith(INTRO):
                return thread
        await thread.send(f"{INTRO}\nDescribe what you need help with. Keep student IDs, passwords, and "
                          "private records out of Discord. Use **Close Ticket** when you’re done.",
                          allowed_mentions=NO_MENTIONS, view=self.close_button)
        return thread

    async def ask_to_close(self, interaction):
        if not self.can_close(interaction):
            await interaction.response.send_message("Only the requester or Esports Staff can close this ticket.",
                                                    ephemeral=True)
            return
        await interaction.response.send_message("Close this ticket? Staff can still read the conversation.",
                                                view=ConfirmClose(self, interaction.user.id, interaction.channel_id),
                                                ephemeral=True)

    async def close(self, interaction):
        if not self.can_close(interaction):
            await interaction.response.send_message("Only the requester or Esports Staff can close this ticket.",
                                                    ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        async with self.lock:
            try:
                await interaction.channel.edit(locked=True, archived=True, reason="Close CSUCI support ticket")
                self.bot.store.forget_ticket(interaction.channel_id)
                reply = "Ticket closed."
            except (discord.DiscordException, sqlite3.Error) as error:
                logging.getLogger("dolphin").warning("Ticket close failed (%s)", type(error).__name__)
                reply = "DOLPHIN couldn’t close this ticket. Ask Esports Staff to close it."
        await interaction.followup.send(reply, ephemeral=True)
