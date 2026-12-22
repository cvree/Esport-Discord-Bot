"""Discord.py DOLPHIN runtime. Guild-scoped commands, no privileged intents."""

import argparse
import asyncio
import logging
from pathlib import Path
import random
import sqlite3
import sys
import traceback
from typing import Literal
from urllib.parse import urlsplit

import discord
from discord import app_commands
from discord.ext import tasks

from src.credentials import load_token
from src import instagram, rsvp
from src.lfg import ClubStore, cleaned
from src.model import BUILDER, GUILD, ROOT, SNOWFLAKE, load_config, officer_fields, read_json
from src.media_rotation import MediaRotation
from src.resources import SOCIAL_LINKS
from src.role_picker import PICKER_KEY, RolePicker
from src.tickets import TicketDesk
from src.volunteers import VolunteerPrompts

GUILD_OBJECT = discord.Object(id=int(GUILD))
NO_MENTIONS = discord.AllowedMentions.none()
COMMANDS = ("help", "events", "lounge", "join", "officers", "teams", "tryouts",
            "socials", "suggest", "clip", "randomgame", "coinflip", "trivia", "dolphin", "meta", "rsvp", "media-rotation")


def public_clip(raw):
    url = urlsplit(raw)
    trusted = {"clips.twitch.tv", "www.twitch.tv", "twitch.tv", "youtube.com",
               "www.youtube.com", "youtu.be"}
    if (url.scheme != "https" or url.hostname not in trusted or url.username or url.password
            or url.port is not None or not url.path.strip("/") or any(c.isspace() for c in raw)
            or len(raw) > 350 or "<" in raw or ">" in raw):
        raise ValueError("Use an HTTPS clip or video link from Twitch or YouTube.")
    return raw


def format_embed(title, description):
    return discord.Embed(title=title, description=description, color=0x168EFF)


class TargetCommands(app_commands.CommandTree):
    async def interaction_check(self, interaction):
        if interaction.guild_id != int(GUILD):
            await interaction.response.send_message("Available in CSUCI Esports staging.", ephemeral=True)
            return False
        return True

    async def on_error(self, interaction, error):
        original = getattr(error, "original", error)
        command = getattr(getattr(interaction, "command", None), "qualified_name", "unknown")
        if isinstance(original, ValueError):
            message = str(original)
        elif isinstance(original, discord.Forbidden):
            message = "DOLPHIN is missing permission for this action."
        else:
            message = "DOLPHIN couldn’t complete that action."
        frames = traceback.extract_tb(original.__traceback__, limit=-1)
        location = f"{Path(frames[0].filename).name}:{frames[0].lineno}" if frames else "unknown"
        logging.getLogger("dolphin").warning("Command /%s failed [%s] at %s",
                                             command, type(original).__name__, location)
        if interaction.response.is_done():
            await interaction.followup.send(message, ephemeral=True)
        else:
            await interaction.response.send_message(message, ephemeral=True)


class TriviaView(discord.ui.View):
    def __init__(self, user, row):
        super().__init__(timeout=90)
        self.owner, self.answer = user, row[1]
        options = row[1:].copy()
        random.shuffle(options)
        selector = discord.ui.Select(placeholder="Choose an answer",
                                     options=[discord.SelectOption(label=v) for v in options])
        async def select(interaction):
            if interaction.user.id != self.owner or interaction.guild_id != int(GUILD):
                await interaction.response.send_message("Start your own round with /trivia.", ephemeral=True)
                return
            label = "Correct!" if selector.values[0] == self.answer else "Answer: " + self.answer
            await interaction.response.edit_message(content=label, embed=None, view=None)
            self.stop()
        selector.callback = select
        self.add_item(selector)


class Dolphin(discord.Client):
    def __init__(self, settings, ids, roles, expected_id, sync=False):
        voice = settings["enable_temporary_voice"]
        super().__init__(intents=discord.Intents(guilds=True, voice_states=voice, guild_reactions=True, dm_messages=True),
                         allowed_mentions=NO_MENTIONS)
        self.tree = TargetCommands(self)
        self.cfg = load_config()
        self.settings = settings
        self.expected_id, self.sync = expected_id, sync
        self.channel_ids = ids
        self.role_ids = roles
        self.store = ClubStore(ROOT / ".local/community.sqlite3")
        self.voice_lock = asyncio.Lock()
        self.tickets = TicketDesk(self)
        self.volunteers = VolunteerPrompts(self)
        self.role_picker = RolePicker(self)
        self.rotation = MediaRotation(self)
        register(self)

    async def setup_hook(self):
        if str(self.user.id) != self.expected_id or str(self.user.id) == BUILDER:
            raise ValueError("Use the separate DOLPHIN bot credential and matching application ID.")
        await self.fetch_guild(int(GUILD))
        registered = self.tree.get_commands(guild=GUILD_OBJECT)
        if {c.name for c in registered} != set(COMMANDS):
            raise RuntimeError("The DOLPHIN command catalog failed validation.")
        self.add_view(self.tickets.open_button)
        self.add_view(self.tickets.close_button)
        if self.volunteers.enabled:
            self.add_view(self.volunteers)
        if self.sync:
            await self.tree.sync(guild=GUILD_OBJECT)
            print("DOLPHIN commands are ready in CSUCI Esport 2027.", flush=True)
        self.sweep.start()
        self.instagram_feed.start()
        self.rsvp_reminders.start()
        self.media_turns.start()

    async def on_ready(self):
        print("DOLPHIN is online. Try /help in a member chat.", flush=True)
        try:
            await self.tickets.publish_panel()
        except (discord.DiscordException, ValueError, KeyError) as error:
            logging.getLogger("dolphin").warning("Ticket panel could not start (%s)", type(error).__name__)
        try:
            await self.role_picker.publish()
            if self.role_picker.messages:
                print(f"DOLPHIN role picker is ready with {len(self.role_picker.messages)} panels.", flush=True)
        except (discord.DiscordException, ValueError, KeyError) as error:
            logging.getLogger("dolphin").warning("Role picker could not start (%s)", type(error).__name__)

    async def on_message(self, message):
        try:
            await self.volunteers.receive(message)
        except discord.NotFound:
            return
        except (discord.DiscordException, KeyError, ValueError, sqlite3.Error) as error:
            logging.getLogger("dolphin").warning("Club help reply failed (%s).", type(error).__name__)

    async def on_raw_reaction_add(self, payload):
        await self.role_picker.react(payload, adding=True)

    async def on_raw_reaction_remove(self, payload):
        await self.role_picker.react(payload, adding=False)

    async def mapped_channel(self, key):
        cid = self.channel_ids[key]
        channel = self.get_channel(cid) or await self.fetch_channel(cid)
        if channel.guild.id != int(GUILD):
            raise ValueError("The channel map must point to the verified staging guild.")
        return channel

    @tasks.loop(minutes=10)
    async def instagram_feed(self):
        try:
            token = load_token("instagram-unified", missing_ok=True)
            unified = token is not None
            if not unified:
                token = load_token("instagram", missing_ok=True)
            if token is None:
                return
            channel = await self.mapped_channel("socials")
            if channel.name != "socials" or not isinstance(channel, discord.TextChannel):
                raise ValueError("Instagram needs the verified #socials text channel.")

            async def send(post):
                await channel.send(f"**New on Instagram**\n{post.url}", nonce=post.media_id,
                                   allowed_mentions=NO_MENTIONS)

            await instagram.deliver(await instagram.fetch_posts(token, unified=unified), send)
        except (discord.DiscordException, ValueError, RuntimeError, KeyError, OSError) as error:
            logging.warning("Instagram feed could not post (%s). Check the token and #socials access.",
                            type(error).__name__)

    @instagram_feed.before_loop
    async def before_instagram_feed(self):
        await self.wait_until_ready()

    @tasks.loop(seconds=30)
    async def rsvp_reminders(self):
        try:
            await rsvp.send_due(self)
        except (discord.DiscordException, ValueError, OSError, KeyError, sqlite3.Error) as error:
            logging.getLogger("dolphin").warning("RSVP reminder check failed (%s).", type(error).__name__)

    @rsvp_reminders.before_loop
    async def before_rsvp_reminders(self):
        await self.wait_until_ready()

    @tasks.loop(minutes=1)
    async def media_turns(self):
        try:
            await self.rotation.refresh()
        except (discord.DiscordException, ValueError, OSError, KeyError, sqlite3.Error) as error:
            logging.getLogger("dolphin").warning("Media rotation refresh failed (%s).", type(error).__name__)

    @media_turns.before_loop
    async def before_media_turns(self):
        await self.wait_until_ready()

    @tasks.loop(seconds=50)
    async def sweep(self):
        if self.settings["enable_temporary_voice"]:
            guild = self.get_guild(int(GUILD))
            if guild:
                async with self.voice_lock:
                    for cid in self.store.rooms():
                        await self.clean_room(guild, cid)

    @sweep.before_loop
    async def before_sweep(self):
        await self.wait_until_ready()

    async def clean_room(self, guild, cid):
        room = guild.get_channel(cid)
        if room is None:
            self.store.room(cid, False)
        elif (isinstance(room, discord.VoiceChannel) and room.category
              and room.category.name == self.settings["temporary_voice_category"]
              and room.name.startswith("Dolphin room ") and not room.members):
            try:
                await room.delete(reason="Empty DOLPHIN temporary room")
            except discord.NotFound:
                pass
            except discord.HTTPException:
                return
            self.store.room(cid, False)

    async def on_voice_state_update(self, member, before, after):
        if (not self.settings["enable_temporary_voice"] or member.bot
                or member.guild.id != int(GUILD) or before.channel == after.channel):
            return
        async with self.voice_lock:
            if before.channel and before.channel.id in self.store.rooms():
                await self.clean_room(member.guild, before.channel.id)
            if (after.channel is None or after.channel.id != self.channel_ids.get("join-to-create")
                    or not member.voice or member.voice.channel.id != after.channel.id):
                return
            categories = [c for c in member.guild.categories
                          if c.name == self.settings["temporary_voice_category"]]
            if len(categories) != 1 or len(self.store.rooms()) >= 12:
                return
            if self.store.cooldown((f"voice:{member.id}", 60)):
                return
            try:
                room = await member.guild.create_voice_channel(
                    f"Dolphin room {random.randrange(1000,9999)}", category=categories[0],
                    user_limit=12, reason="DOLPHIN Join to Create")
                self.store.room(room.id, True)
                if member.voice and member.voice.channel.id == after.channel.id:
                    await member.move_to(room, reason="DOLPHIN Join to Create")
            except discord.HTTPException as error:
                logging.getLogger("dolphin").warning("Temporary voice action returned %s", error.status)


def game_preferences(game_roles, role_ids, member):
    held_roles = {role.id for role in getattr(member, "roles", ())}
    return [name for name, role_key in game_roles.items()
            if role_ids.get(role_key) in held_roles]


def register(bot):
    cfg, links = bot.cfg, bot.cfg["links"]
    tree = bot.tree
    game_roles = {game["name"]: game["role"] for game in cfg["games"]}
    names = list(game_roles)

    async def suggest_game(interaction: discord.Interaction, current: str):
        if interaction.guild_id != int(GUILD):
            return []
        preferences = set(game_preferences(game_roles, bot.role_ids, interaction.user))
        query = current.strip().casefold()
        matches = [name for name in names if query in name.casefold()]
        matches.sort(key=lambda name: name not in preferences)
        return [app_commands.Choice(name=name, value=name) for name in matches[:25]]

    def command(name, description):
        return tree.command(name=name, description=description, guild=GUILD_OBJECT)

    async def reply(interaction, title, content, *, fields=None, view=None, art=None):
        item = format_embed(title, content)
        for field in fields or []:
            item.add_field(**field, inline=False)
        assets = {}
        if art:
            file = ROOT / "graphics/export" / f"{art}.png"
            if file.is_file():
                item.set_image(url=f"attachment://{file.name}")
                assets["file"] = discord.File(file, description=title)
        try:
            await interaction.response.send_message(embed=item, ephemeral=True, view=view, **assets)
        except AttributeError:
            # discord.py marks this response done after Discord accepts it and
            # before it decodes the returned message. Plain replies need no
            # decoded message to finish.
            if view is not None or not interaction.response.is_done():
                raise
            logging.getLogger("dolphin").warning("Discord delivered the reply before callback decoding failed.")

    def rate(interaction, group, seconds):
        delay = bot.store.cooldown((f"{group}:{interaction.user.id}", seconds))
        if delay:
            raise ValueError(f"Try again in {delay} seconds.")

    def picker_channel():
        picker = bot.channel_ids.get(PICKER_KEY)
        return f"<#{picker}>" if picker else "**Channels & Roles**"

    @command("media-rotation", "Open, find or stop the staff content rotation in #media-planning.")
    @app_commands.describe(days="Days per turn when starting a rotation (default 7)")
    async def media_rotation(interaction: discord.Interaction, action: Literal["start", "status", "stop"],
                            days: app_commands.Range[int, 1, 30] = 7):
        await bot.rotation.manage(interaction, action, days)

    @command("rsvp", "Post an event RSVP with an opt-in reminder.")
    @app_commands.describe(title="Event name", starts="Date and time with UTC offset")
    async def rsvp_command(interaction: discord.Interaction, title: str, starts: str):
        await rsvp.create(bot, interaction, title, starts)

    @command("help", "See your games, useful channels and DOLPHIN commands.")
    async def help_command(interaction: discord.Interaction):
        name = discord.utils.escape_mentions(discord.utils.escape_markdown(interaction.user.display_name))
        preferences = game_preferences(game_roles, bot.role_ids, interaction.user)
        games = (f"**Your games** · {', '.join(preferences)}"
                 if preferences else f"Pick your games in {picker_channel()}.")
        await reply(interaction, f"Hi {name}!", games + "\n" +
                    f"<#{bot.channel_ids['event-announcements']}>",
                    fields=[{"name": "Commands", "value": " ".join(f"`/{name}`" for name in COMMANDS)}])

    @command("lounge", "Get official CSUCI Esports Lounge hours and directions.")
    async def lounge(interaction: discord.Interaction):
        await reply(interaction, "Esports Lounge · Trinity Hall",
                    f"[Current hours and directions]({links['lounge']})\n"
                    f"Closures, schedule changes, and equipment: <#{bot.channel_ids['lounge-updates']}>.")

    @command("join", "Find club registration and the university contact.")
    async def join(interaction: discord.Interaction):
        await reply(interaction, "Join the Club", f"[Sign in to CI Sync to join]({links['register']}) · [University contact]({links['contact']})")

    @command("events", "List scheduled Discord events and link to campus events.")
    async def events(interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True, thinking=True)
        events = await interaction.guild.fetch_scheduled_events()
        rows = [f"[{discord.utils.escape_markdown(e.name)}]({e.url}) · <t:{int(e.start_time.timestamp())}:f>"
                for e in sorted(events, key=lambda e: e.start_time)
                if e.status in (discord.EventStatus.scheduled, discord.EventStatus.active)][:8]
        rows.append(f"[Campus esports calendar]({links['events']})")
        await interaction.followup.send(embed=format_embed("Upcoming Events", "\n".join(rows)), ephemeral=True)

    @command("officers", "See who handles club, media and competitive operations.")
    async def officers(interaction: discord.Interaction):
        await reply(interaction, "Meet Your Officers", f"{cfg['roster']['term']} · [Campus contact]({links['contact']})",
                    fields=officer_fields(cfg))

    @command("teams", "Find official rosters and team information.")
    async def teams(interaction: discord.Interaction):
        await reply(interaction, "Competitive Teams",
                    ", ".join(g["name"] for g in cfg["competitive"]) + " · "
                    f"<#{bot.channel_ids['team-information']}>", art="team-games")

    @command("tryouts", "Find official tryout announcements.")
    async def tryouts(interaction: discord.Interaction):
        await reply(interaction, "Tryouts", f"See <#{bot.channel_ids['tryouts']}> for confirmed dates and details.",
                    art="team-games")

    @command("socials", "Get the club website and social links.")
    async def socials(interaction: discord.Interaction):
        await reply(interaction, "Club links", " · ".join(f"[{label}]({links[key]})"
                    for key, label in SOCIAL_LINKS.items()))

    @command("suggest", "Share a suggestion in the club’s suggestions forum.")
    async def suggest(interaction: discord.Interaction, title: str, idea: str):
        title, idea = cleaned(title, 80, required=True), cleaned(idea, 500, required=True)
        rate(interaction, "suggest", 3600)
        await interaction.response.defer(ephemeral=True, thinking=True)
        forum = await bot.mapped_channel("suggestions")
        post = await forum.create_thread(name=title, content=f"Submitted by <@{interaction.user.id}>\n{idea}",
                                         allowed_mentions=NO_MENTIONS)
        await interaction.followup.send(f"Posted in {post.thread.mention}.", ephemeral=True)

    @command("clip", "Share your Twitch or YouTube clip with consent.")
    async def clip(interaction: discord.Interaction, link: str, permission_to_share: bool):
        if not permission_to_share:
            raise ValueError("Confirm you have permission to share this clip.")
        link = public_clip(link)
        rate(interaction, "clip", 900)
        await interaction.response.defer(ephemeral=True, thinking=True)
        channel = await bot.mapped_channel("gaming-clips")
        await channel.send(f"Clip shared by <@{interaction.user.id}> · {link}")
        await interaction.followup.send("Clip shared.", ephemeral=True)

    @command("randomgame", "Pick a game at random.")
    @app_commands.describe(my_games="Pick only from your game roles")
    async def random_game(interaction: discord.Interaction, my_games: bool = False):
        pool = game_preferences(game_roles, bot.role_ids, interaction.user) if my_games else names
        games = [name for name in pool if name != "Other Games"]
        if not games:
            await reply(interaction, "Pick your games", f"Choose a game in {picker_channel()} and try again.")
            return
        game = random.choice(games)
        await reply(interaction, game, "", art=game_roles[game])

    @command("coinflip", "Flip a coin to settle a friendly choice.")
    async def coinflip(interaction: discord.Interaction):
        await reply(interaction, "Coin flip", random.choice(("Heads", "Tails")))

    @command("trivia", "Answer a quick gaming trivia question.")
    async def trivia(interaction: discord.Interaction):
        rate(interaction, "trivia", 10)
        question = random.choice(bot.settings["trivia"])
        await reply(interaction, "DOLPHIN Trivia", question[0], view=TriviaView(interaction.user.id, question))

    @command("dolphin", "Get a random dolphin reaction.")
    async def dolphin(interaction: discord.Interaction):
        files = sorted((ROOT / "emojis").glob("dolphin_*.png"))
        chosen = random.choice(files)
        await interaction.response.send_message(chosen.stem.replace("_", " ").title(),
                                                file=discord.File(chosen), ephemeral=True)

    @command("meta", "Find game discussions.")
    @app_commands.autocomplete(game=suggest_game)
    async def meta(interaction: discord.Interaction, game: str | None = None):
        selected = next((name for name in names if game and name.casefold() == game.strip().casefold()), None)
        if game and selected is None:
            raise ValueError("Choose a game from the list.")
        forum_id = bot.channel_ids.get("game-forum")
        if forum_id and isinstance(bot.get_channel(forum_id), discord.ForumChannel):
            content = f"Ask for tips or share updates in <#{forum_id}>. Choose the game’s tag."
        else:
            game = game_roles.get(selected, "").removeprefix("game-")
            game = {"super-smash-bros": "smash", "other-games": "variety-games"}.get(game, game)
            destination = bot.channel_ids.get(game) or bot.channel_ids.get("general")
            content = f"Find tips and share your own in <#{destination}>." if destination else f"Pick a game in {picker_channel()}."
        await reply(interaction, selected or "Game resources", content, art=game_roles.get(selected))

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sync", action="store_true", help="Register guild-scoped slash commands in staging.")
    args = parser.parse_args()
    local = read_json(ROOT / ".local/dolphin.json")
    verified = read_json(ROOT / ".local/verification.json")
    if not verified.get("verified") or not SNOWFLAKE.fullmatch(local["application_id"]):
        raise ValueError("Set the DOLPHIN application ID and complete staging verification.")
    settings = read_json(ROOT / "config/dolphin.json")
    channels = {key: int(value) for key, value in verified["channels"].items()}
    roles = {key: int(value) for key, value in verified["roles"].items()}

    async def run():
        # Persistent views bind to the running event loop at construction.
        async with Dolphin(settings, channels, roles, local["application_id"], args.sync) as bot:
            await bot.start(load_token("dolphin"))

    # Limit library diagnostics. Application errors report classes and Discord statuses only.
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s %(message)s")
    try:
        asyncio.run(run())
    except KeyboardInterrupt:
        return


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, OSError, KeyError, discord.DiscordException) as error:
        print("DOLPHIN stopped (" + type(error).__name__ + "). See START_HERE.md for setup.", file=sys.stderr)
        raise SystemExit(1) from None
