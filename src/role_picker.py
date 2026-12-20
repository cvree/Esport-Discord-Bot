"""Reaction role panels for the opt-in game and announcement roles."""

import asyncio
import logging

import discord

from src.model import GUILD
from src.volunteers import INTERESTS


PICKER_KEY = "pick-your-roles"
PICKER_ROLE = "DOLPHIN Role Picker"
OPT_IN_KINDS = {"game", "notification", "volunteer"}
PANEL_MARKER = "CSUCI opt-in roles · "
SECTIONS = (
    ("What games are you interested in?", "🎮 Pick your games", 0x168EFF),
    ("More games", "🕹️ More games", 0x6E59DB),
    ("What updates would you like?", "📣 Events and alerts", 0x14806F),
)


def panel_options(cfg, *, include_volunteers=True):
    roles = {role["key"]: role["name"] for role in cfg["roles"] if role["kind"] in OPT_IN_KINDS}
    prompts = {prompt["title"]: prompt["options"] for prompt in cfg["onboarding"]["prompts"]}
    sections = []
    for prompt, title, color in SECTIONS:
        options = []
        for item in prompts[prompt]:
            key, = item["roles"]
            options.append((item["title"], key, roles[key], item["emoji"], item.get("custom_emoji")))
        if len(options) > 20 or len({icon for _, _, _, icon, _ in options}) != len(options):
            raise ValueError(f"Give every option in {title} its own reaction.")
        sections.append((title, color, options))
    if include_volunteers and INTERESTS.keys() <= roles.keys():
        options = [(label, key, roles[key], icon, None) for key, (label, icon) in INTERESTS.items()]
        sections.append(("Would you like to help the club?", 0x9E4176, options))
    return sections


def emoji_key(emoji):
    return getattr(emoji, "id", None) or str(emoji).replace("\ufe0f", "")


class RolePicker:
    def __init__(self, bot):
        self.bot = bot
        self.messages = {}
        self.lock = asyncio.Lock()

    async def publish(self):
        if PICKER_KEY not in self.bot.channel_ids:
            return
        async with self.lock:
            channel = await self.bot.mapped_channel(PICKER_KEY)
            if channel.name != PICKER_KEY or not isinstance(channel, discord.TextChannel):
                raise ValueError("The picker must use the verified text channel.")
            emojis = {e.name: e for e in await channel.guild.fetch_emojis() if e.available and not e.roles}
            existing = {}
            async for post in channel.history(limit=40):
                if post.author.id != self.bot.user.id or len(post.embeds) != 1:
                    continue
                marker = post.embeds[0].footer.text or ""
                if marker.startswith(PANEL_MARKER):
                    if marker in existing:
                        raise ValueError("Review duplicate DOLPHIN role panels.")
                    existing[marker] = post
            messages = {}
            volunteer_view = getattr(self.bot, "volunteers", None)
            enabled = volunteer_view is not None and volunteer_view.enabled
            panels = panel_options(self.bot.cfg, include_volunteers=enabled)
            for index, (title, color, options) in enumerate(panels, start=1):
                marker = PANEL_MARKER + str(index)
                rows, choices = [], {}
                for label, key, name, fallback, custom in options:
                    emoji = emojis.get(custom, fallback)
                    choices[emoji_key(emoji)] = (emoji, key, name)
                    rows.append(f"{emoji}  **{label}**")
                description = "\n".join(rows) + "\n\nTap the matching emoji below. Tap it again to remove the role."
                volunteer_panel = enabled and index > len(SECTIONS)
                if volunteer_panel:
                    description += ("\n\nThese roles show what you’d like to help with. Interested in being an officer "
                                    "or have feedback? Use a button to get a private DM prompt.")
                    if join := self.bot.channel_ids.get("join-the-club"):
                        description += f"\n\nReady to join? See <#{join}>."
                card_view = {"view": volunteer_view} if volunteer_panel else {}
                embed = discord.Embed(title=title, description=description, color=color)
                embed.set_footer(text=marker)
                post = existing.get(marker)
                if post is None:
                    post = await channel.send(embed=embed, **card_view)
                elif (post.embeds[0].title, post.embeds[0].description, post.embeds[0].color) != (
                        title, description, embed.color) or (volunteer_panel and not post.components):
                    post = await post.edit(embed=embed, **card_view)
                seeded = {emoji_key(reaction.emoji) for reaction in post.reactions if reaction.me}
                for icon, (emoji, _, _) in choices.items():
                    if icon not in seeded:
                        await post.add_reaction(emoji)
                messages[post.id] = choices
            self.messages = messages

    async def react(self, payload, *, adding):
        if (payload.guild_id != int(GUILD) or payload.channel_id != self.bot.channel_ids.get(PICKER_KEY)
                or payload.user_id == self.bot.user.id or getattr(payload, "burst", False)):
            return
        async with self.lock:
            choice = self.messages.get(payload.message_id, {}).get(emoji_key(payload.emoji))
            if choice is None:
                return
            _, key, name = choice
            guild = self.bot.get_guild(payload.guild_id)
            role = guild.get_role(self.bot.role_ids.get(key)) if guild else None
            if (role is None or role.name != name or role.managed or role.permissions.value
                    or guild.me is None or not guild.me.guild_permissions.manage_roles or role >= guild.me.top_role):
                return
            try:
                member = payload.member if adding else None
                member = member or await guild.fetch_member(payload.user_id)
                if not member.bot and not getattr(member, "pending", False):
                    if adding:
                        await member.add_roles(role, reason="CSUCI opt-in reaction")
                    else:
                        await member.remove_roles(role, reason="CSUCI opt-in reaction removed")
            except discord.NotFound:
                return
            except discord.HTTPException as error:
                logging.getLogger("dolphin").warning("Role picker returned HTTP %s.", error.status)
