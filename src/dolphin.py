"""Discord.py DOLPHIN runtime. Guild-scoped commands, no privileged intents."""

import argparse
import asyncio
from datetime import UTC, datetime
import logging
from pathlib import Path
import random
import sys
import traceback
from urllib.parse import urlsplit

import discord
from discord import app_commands
from discord.ext import tasks

from src.credentials import load_token
from src import instagram
from src.lfg import ClubStore, cleaned
from src.model import BUILDER, GUILD, ROOT, SNOWFLAKE, load_config, officer_fields, read_json
from src.resources import SOCIAL_LINKS
from src.tickets import TicketDesk

GUILD_OBJECT = discord.Object(id=int(GUILD))
NO_MENTIONS = discord.AllowedMentions.none()
COMMANDS = ("help", "lfg", "duo", "events", "lounge", "join", "officers", "teams", "tryouts",
            "socials", "suggest", "kudos", "clip", "randomgame", "coinflip", "trivia", "dolphin", "meta")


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


def group_embed(group, image=None):
    players = ", ".join(f"<@{uid}>" for uid in group["players"]) or "Open spots available"
    body = f"**{group['pace']} · {discord.utils.escape_markdown(group['mode'])}**\n"
    body += f"Host: <@{group['owner']}> · Starts <t:{group['start_at']}:f>\n"
    if group["rank"]:
        body += "Experience: " + discord.utils.escape_markdown(group["rank"]) + "\n"
    if group["description"]:
        body += "\n" + discord.utils.escape_markdown(group["description"]) + "\n"
    item = format_embed(group["game"] + (" · Closed" if group["inactive"] else " · Looking for group"), body)
    item.add_field(name=f"Joined · {len(group['players'])}/{group['slots']}", value=players, inline=False)
    item.set_footer(text=f"DOLPHIN lobby {group['id']}")
    if image:
        item.set_image(url=image)
    return item


def lobby_image(message):
    urls = [embed.image.url for embed in message.embeds] + [file.url for file in message.attachments]
    for url in filter(None, urls):
        parsed = urlsplit(url)
        filename = parsed.path.rsplit("/", 1)[-1]
        if (parsed.scheme == "https" and parsed.hostname in {"cdn.discordapp.com", "media.discordapp.net"}
                and parsed.path.startswith("/attachments/") and filename.startswith("game-")
                and filename.endswith(".png")):
            return parsed._replace(query="", fragment="").geturl()
    return None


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


class LobbyView(discord.ui.View):
    def __init__(self, bot, group, *, disabled=False):
        super().__init__(timeout=None)
        self.bot = bot
        self.group = group
        for action, style in (("join", discord.ButtonStyle.primary), ("leave", discord.ButtonStyle.secondary),
                              ("close", discord.ButtonStyle.secondary)):
            button = discord.ui.Button(label=action.title(), style=style, disabled=disabled,
                                       custom_id=f"csuci:lfg:{group}:{action}")
            async def callback(interaction, choice=action):
                await self.click(interaction, choice)
            button.callback = callback
            self.add_item(button)

    async def click(self, interaction, choice):
        if interaction.guild_id != int(GUILD) or interaction.channel_id != self.bot.channel_ids["looking-for-group"]:
            await interaction.response.send_message("That lobby belongs to staging.", ephemeral=True)
            return
        await interaction.response.defer(ephemeral=True, thinking=True)
        async with self.bot.group_lock:
            group = self.bot.store.get(self.group)
            if not group or group["message"] != interaction.message.id:
                await interaction.followup.send("This lobby is no longer active.", ephemeral=True)
                return
            try:
                result = self.bot.store.act(self.group, interaction.user.id, choice)
            except ValueError as error:
                await interaction.followup.send(str(error), ephemeral=True)
                return
            group = self.bot.store.get(self.group)
            try:
                await interaction.message.edit(embed=group_embed(group, lobby_image(interaction.message)),
                                               allowed_mentions=NO_MENTIONS,
                                               view=LobbyView(self.bot, self.group, disabled=group["inactive"]))
            except discord.HTTPException:
                result += " The public card couldn’t be refreshed."
        await interaction.followup.send(result, ephemeral=True)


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
        super().__init__(intents=discord.Intents(guilds=True, voice_states=voice), allowed_mentions=NO_MENTIONS)
        self.tree = TargetCommands(self)
        self.cfg = load_config()
        self.settings = settings
        self.expected_id, self.sync = expected_id, sync
        self.channel_ids = ids
        self.role_ids = roles
        self.store = ClubStore(ROOT / ".local/community.sqlite3")
        self.group_lock = asyncio.Lock()
        self.voice_lock = asyncio.Lock()
        self.tickets = TicketDesk(self)
        register(self)

    async def setup_hook(self):
        if str(self.user.id) != self.expected_id or str(self.user.id) == BUILDER:
            raise ValueError("Use the separate DOLPHIN bot credential and matching application ID.")
        await self.fetch_guild(int(GUILD))
        registered = self.tree.get_commands(guild=GUILD_OBJECT)
        if {c.name for c in registered} != set(COMMANDS):
            raise RuntimeError("The DOLPHIN command catalog failed validation.")
        for group, message in self.store.active_message_ids():
            self.add_view(LobbyView(self, group), message_id=message)
        self.add_view(self.tickets.open_button)
        self.add_view(self.tickets.close_button)
        if self.sync:
            await self.tree.sync(guild=GUILD_OBJECT)
            print("DOLPHIN commands are ready in CSUCI Esport 2027.", flush=True)
        self.sweep.start()
        self.instagram_feed.start()

    async def on_ready(self):
        print("DOLPHIN is online. Try /help in #bot-commands.", flush=True)
        try:
            await self.tickets.publish_panel()
        except (discord.DiscordException, ValueError, KeyError) as error:
            logging.getLogger("dolphin").warning("Ticket panel could not start (%s)", type(error).__name__)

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

    @tasks.loop(seconds=50)
    async def sweep(self):
        async with self.group_lock:
            for group, message in self.store.expired_posts():
                try:
                    channel = await self.mapped_channel("looking-for-group")
                    post = await channel.fetch_message(message)
                    await post.edit(embed=group_embed(self.store.get(group), lobby_image(post)),
                                    allowed_mentions=NO_MENTIONS,
                                    view=LobbyView(self, group, disabled=True))
                except discord.NotFound:
                    pass
                except discord.HTTPException:
                    continue
                self.store.mark_expired(group)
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
    pace_choices = [app_commands.Choice(name=n, value=n) for n in ("Casual", "Competitive")]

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

    @command("help", "See your games, useful channels and DOLPHIN commands.")
    async def help_command(interaction: discord.Interaction):
        name = discord.utils.escape_mentions(discord.utils.escape_markdown(interaction.user.display_name))
        preferences = game_preferences(game_roles, bot.role_ids, interaction.user)
        games = (f"**Your games** · {', '.join(preferences)}"
                 if preferences else "Pick your games in **Channels & Roles**.")
        await reply(interaction, f"Hi {name}!", games + "\n" +
                    f"<#{bot.channel_ids['looking-for-group']}> · <#{bot.channel_ids['event-announcements']}>",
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

    @command("kudos", "Thank a server member in bot-commands.")
    async def kudos(interaction: discord.Interaction, member: discord.Member, thanks: str):
        if member.id == interaction.user.id or member.bot:
            raise ValueError("Choose another community member.")
        thanks = cleaned(thanks, 220, required=True)
        rate(interaction, "kudos", 900)
        await interaction.response.defer(ephemeral=True, thinking=True)
        channel = await bot.mapped_channel("bot-commands")
        await channel.send(embed=format_embed("Kudos", f"<@{interaction.user.id}> thanked <@{member.id}>.\n{thanks}"))
        await interaction.followup.send("Kudos shared without sending a ping.", ephemeral=True)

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
    @app_commands.describe(my_games="Pick only from the games you chose in Channels & Roles")
    async def random_game(interaction: discord.Interaction, my_games: bool = False):
        pool = game_preferences(game_roles, bot.role_ids, interaction.user) if my_games else names
        games = [name for name in pool if name != "Other Games"]
        if not games:
            await reply(interaction, "Pick your games", "Choose a game in **Channels & Roles** and try again.")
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
            content = f"Find other players in <#{bot.channel_ids['looking-for-group']}>."
        await reply(interaction, selected or "Game resources", content, art=game_roles.get(selected))

    async def publish(interaction, game, mode, pace, rank, count, time, description, notify):
        game = next((name for name in names if name.casefold() == game.strip().casefold()), None)
        if game is None:
            raise ValueError("Choose a game from the list.")
        delay = bot.store.cooldown((f"lfg:{interaction.user.id}", bot.settings["lfg_cooldown_seconds"]))
        if delay:
            raise ValueError(f"Try again in {delay} seconds.")
        group = bot.store.create(interaction.user.id, game, mode, pace, rank, count, time, description)
        await interaction.response.defer(ephemeral=True, thinking=True)
        try:
            channel = await bot.mapped_channel("looking-for-group")
            ping = None
            if notify and bot.settings["allow_game_notifications"] and game != "Other Games":
                rid = bot.role_ids[game_roles[game]]
                role = interaction.guild.get_role(rid)
                if (role and isinstance(interaction.user, discord.Member)
                        and role in interaction.user.roles and channel.permissions_for(interaction.guild.me).mention_everyone):
                    cooldown = bot.store.cooldown(
                        (f"ping:game:{rid}", bot.settings["ping_per_game_seconds"]),
                        (f"ping:member:{interaction.user.id}", bot.settings["ping_per_member_seconds"]))
                    if not cooldown:
                        ping = role
            file = ROOT / "graphics/export" / f"{game_roles[game]}.png"
            artwork = file.is_file() and channel.permissions_for(interaction.guild.me).attach_files
            attachments = {"file": discord.File(file, description=f"{game} game card")} if artwork else {}
            post = await channel.send(content=ping.mention if ping else None,
                                      allowed_mentions=discord.AllowedMentions(roles=[ping]) if ping else NO_MENTIONS,
                                      embed=group_embed(bot.store.get(group), f"attachment://{file.name}" if artwork else None),
                                      view=LobbyView(bot, group), **attachments)
        except (discord.HTTPException, ValueError):
            bot.store.discard(group)
            raise
        bot.store.bind(group, post.id)
        note = " The opt-in game role was notified." if ping else (" No role was notified." if notify else "")
        await interaction.followup.send(f"[Lobby posted]({post.jump_url}).{note}", ephemeral=True)

    @command("lfg", "Post a lobby other members can join or leave.")
    @app_commands.autocomplete(game=suggest_game)
    @app_commands.choices(pace=pace_choices)
    @app_commands.describe(time="Enter now or YYYY-MM-DDTHH:MM-08:00 with the applicable UTC offset")
    async def lfg(interaction: discord.Interaction, game: str, mode: str, pace: str,
                  count: app_commands.Range[int, 1, 9], time: str = "now", rank: str = "",
                  description: str = "", notify: bool = False):
        await publish(interaction, game, mode, pace, rank, count, time, description, notify)

    @command("duo", "Find one partner for a game.")
    @app_commands.autocomplete(game=suggest_game)
    @app_commands.choices(pace=pace_choices)
    async def duo(interaction: discord.Interaction, game: str, mode: str = "Duo",
                  pace: str = "Casual", time: str = "now", rank: str = "", description: str = ""):
        await publish(interaction, game, mode, pace, rank, 1, time, description, False)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--sync", action="store_true", help="Register guild-scoped slash commands in staging.")
    args = parser.parse_args()
    local = read_json(ROOT / ".local/dolphin.json")
    verified = read_json(ROOT / ".local/verification.json")
    if not verified.get("verified") or not SNOWFLAKE.fullmatch(local["application_id"]):
        raise ValueError("Set the DOLPHIN application ID and complete staging verification.")
    settings = read_json(ROOT / "config/dolphin.json")
    bot = Dolphin(settings, {k: int(v) for k, v in verified["channels"].items()},
                  {k: int(v) for k, v in verified["roles"].items()}, local["application_id"], args.sync)
    # Limit library diagnostics. Application errors report classes and Discord statuses only.
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s %(message)s")
    bot.run(load_token("dolphin"), log_handler=None)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, OSError, KeyError, discord.DiscordException) as error:
        print("DOLPHIN stopped (" + type(error).__name__ + "). See START_HERE.md for setup.", file=sys.stderr)
        raise SystemExit(1) from None
