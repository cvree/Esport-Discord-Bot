"""Channel resources used by both the staging builder and DOLPHIN."""

from src.model import officer_fields

ANIMATED_INTROS = frozenset({"welcome", "pick-your-roles", "join-the-club", "resources"})


def art_path(graphic):
    key = graphic.removeprefix("channel-intros/")
    suffix = "gif" if key in ANIMATED_INTROS else "png"
    return f"{graphic}.{suffix}"


TEAM_SERVERS = {
    "overrivals": "Overwatch + Marvel Rivals",
    "valorant": "VALORANT",
}
SOCIAL_LINKS = {"instagram": "Instagram", "youtube": "YouTube", "twitch": "Twitch", "club": "Club website"}
ROSTER_TEAMS = {"marvel-rivals": "Marvel Rivals · CSUCI Dolphins", "overwatch": "Overwatch",
                "valorant-red": "VALORANT · CSUCI Red"}
GAME_CHAT = {
    "overwatch": ("Overwatch", "**Find a duo or a stack** · Post your role, mode, and when you’re queueing. Swap hero tips and share a play while you wait."),
    "deadlock": ("Deadlock", "**Find a squad** · Share your build, lane, or queue time. Ask for feedback on your next match."),
    "marvel-rivals": ("Marvel Rivals", "**Build a team-up** · Drop your main, preferred role, and when you can play."),
    "valorant": ("VALORANT", "**Find a stack** · Post your rank or mode, your agent, and when you’re queueing. Share lineups and clips between games."),
    "smash": ("Smash", "**Set up friendlies** · Tell us who you main and when you can play. Share a replay or a wild finish."),
    "variety-games": ("Variety Games", "**Start a game night** · Name the game, your platform, and a time. Ask who’s in."),
}
GAME_MARKS = {
    "overwatch": ("game_overwatch", "🛡️"), "deadlock": ("game_deadlock", "⚙️"),
    "marvel-rivals": ("game_marvel_rivals", "💥"), "valorant": ("game_valorant", "🎯"),
    "smash": ("game_smash", "🥊"), "variety-games": (None, "🕹️"),
}


def channel_intro(channel, current):
    key = channel["key"]
    if key in current:
        title, body, art, buttons = current[key]
        return title, body or channel.get("topic", ""), art or f"channel-intros/{key}", buttons
    title = channel["name"].replace("-", " ").title().replace("Valorant", "VALORANT")
    body = channel.get("topic") or f"Open this room’s chat to share links with the people in {channel['name']}."
    return title, body, f"channel-intros/{key}", []


def channel_intro_posts(cfg):
    current = resources(cfg)
    return ({channel["key"]: channel_intro(channel, current)
             for category in cfg["categories"] for channel in category["channels"]
             if channel["type"] in (0, 2, 5) and channel["policy"] not in ("ticket", "archive")}
            | {key: (title, body, f"channel-intros/{key}", []) for key, (title, body) in GAME_CHAT.items()})


def resources(cfg):
    links = cfg["links"]
    team_invites = cfg.get("team_invites", {})
    game_icons = cfg.get("welcome_game_emojis", {})
    games = " ".join(game_icons.get(emoji, fallback) for emoji, fallback in GAME_MARKS.values())
    posts = {
        "welcome": ("Welcome to CSUCI Esports!", f"👋 Glad you’re here!\n\n**1. Read the rules** in [[rules]].\n**2. Pick your games and alerts** in [[pick-your-roles]]. {games}\n**3. Say hi** in [[introductions]] or jump into [[general]].\n\nWave, react, or send a sticker when someone joins.", [("Club website", links["club"]), ("Campus esports", links["engage"])]),
        "pick-your-roles": ("Pick your roles", "👇 **Tap the emoji below a list** to add its role. Tap it again to remove the role.\n\n🎮 **Games** · Choose what you play.\n📣 **Events and alerts** · Choose the updates you want.\n\nYou can also change your picks in **Channels & Roles**.", []),
        "introductions": ("Introduce yourself", "Say as much or as little as you’d like. Copy what’s useful.\n\n**Hey, I’m [name or handle]!**\n**About me:** [year, major, transfer or returning student, other interests]\n**Games:** [what you play and when you started]\n**I main:** [roles, heroes, or playstyle]\n**Rank:** [if you play ranked]\n**Usually on:** [days, times, and time zone]\n**Want to queue?** [tag me here, DM me, or reply below]\n\nInterested in competing? See [[esports-servers]].", []),
        "join-the-club": ("Join the Club", "**Current CSUCI students** · Tap **Join in CI Sync** and sign in with your campus account.\n\nQuestions? Use **Contact CSUCI Esports** below.", [("Join in CI Sync", links["register"]), ("Contact CSUCI Esports", links["contact"])]),
        "rules": ("Server Rules", "\n".join(f"{i}. {rule}" for i, rule in enumerate(cfg["rules"], 1)),
                  [("Discord Guidelines", "https://discord.com/guidelines"),
                   ("CSUCI Student Code of Conduct", links["studentCodeOfConduct"]),
                   ("CSUCI Club Policies", links["clubPolicies"])]),
        "resources": ("Resources", "Choose a link below for the club website, campus esports, events, or lounge hours.", [("Club website", links["club"]), ("Campus esports", links["engage"]), ("Events", links["events"]), ("Lounge", links["lounge"])]),
        "meet-the-crew": ("Meet Your Officers", f"{cfg['roster']['term']}. Open a private ticket in [[get-help]] or contact us through the campus esports page.", [("Campus contact", links["contact"])]),
        "socials": ("Club links", "", [(label, links[key]) for key, label in SOCIAL_LINKS.items()]),
        "faq": ("FAQ", "**Do I have to compete?** Casual players are welcome.\n\n**Where do I register?** See [[join-the-club]].\n\n**How do I pick games or alerts?** React in [[pick-your-roles]].\n\n**How do I join a team?** Read [[team-information]] and [[tryouts]].\n\n**Where is the lounge?** See [[lounge-updates]].\n\n**What are the lounge hours?** See [[lounge-updates]].", []),
        "announcements": ("Club Updates", "Club news appears here. Adjust your update preferences in Channels & Roles.", []),
        "event-announcements": ("Upcoming Events", "Open the Discord Events tab to RSVP. Check the official CSUCI calendar for campus events.", [("Campus event calendar", links["events"])]),
        "lounge-updates": ("Esports Lounge", "Find us in Trinity Hall. Check the university page for usual hours and this channel for holiday hours, closures, and other changes.", [("Location and lounge hours", links["lounge"]), ("About the lounge", links["loungeEquipment"])]),
        "team-information": ("Competitive Teams", "Find Overwatch, Marvel Rivals, and VALORANT captains in [[esports-servers]]. Once a captain confirms your place on the roster, an officer can grant access to the private team channels here.", [("Get involved", links["teams"])]),
        "esports-servers": ("Join our team servers", "**OverRivals 2** · Overwatch and Marvel Rivals\n**CSUCI Esports - Valorant** · VALORANT\n\nAsk the captains about tryouts, practices, and joining a roster.", [(label, team_invites[key]) for key, label in TEAM_SERVERS.items() if key in team_invites]),
        "tryouts": ("Tryouts", "Official tryout windows and sign-up instructions will be posted here when confirmed. Choose Tryout Updates in Channels & Roles if you want reminders.", []),
        "match-schedules": ("Match Schedules", "Look here for confirmed fixtures. Match announcements should include date, time zone, opponent and a stream link when available.", []),
        "competitive-updates": ("Competition Updates", "Find confirmed results, fixtures and club team news. See [[team-information]] for roster access.", []),
        "broadcast-information": ("Broadcast & Media", "Start with [[casting-opportunities]] or [[content-creation]]. Get consent before recording other people or sharing their clips.", [("Official Twitch", links["twitch"])]),
        "live-now": ("Club Streams", "The official CSUCI Esports Twitch channel is linked below. Officers can share approved public streams here.", [("Watch on Twitch", links["twitch"])]),
        "report-a-problem": ("Report a Problem", "Use Discord’s built-in Report action on the relevant message when appropriate. Contact a moderator privately or use CSUCI’s official esports contact page. Keep reports, personal information and student records out of public channels.", [("Campus contact", links["contact"])]),
        "officer-hub": ("Officer Handover", "Review the local officer handbook for role assignment, event planning, private moderation and CI Sync procedures.", []),
        "staff-announcements": ("Staff announcements", "📌 Post staff deadlines, schedule changes, and decisions here. Keep meeting discussion and action items in [[staff-meetings]].", []),
        "music-requests": ("Music Requests", "🎵 Join [[music-voice]], then type `m!play Daft Punk One More Time` here to request a song with Jockie Music.\n📋 `m!queue` shows what’s next. `m!skip` skips the current track when you have permission.", [("Jockie commands", "https://www.jockiemusic.com/commands")]),
    }
    return {key: (title, body, f"channel-intros/{key}", buttons)
            for key, (title, body, buttons) in posts.items()}


def embed(cfg, key, spec):
    title, content, _, _ = spec
    output = {"title": title, "color": 0x168EFF}
    if content:
        output["description"] = content
    if key == "rules":
        output["fields"] = [{"name": "Need help?", "value": "Use [[report-a-problem]] to find reporting options."}]
    if key == "meet-the-crew":
        output["fields"] = officer_fields(cfg)
    if key == "lounge-updates":
        equipment = cfg["lounge_equipment"]
        availability = "\n".join([equipment["summary"], *equipment["specifications"]])
        output["fields"] = [{"name": "Available equipment", "value": availability}]
    if key == "team-information" and (rosters := cfg.get("team_rosters")):
        output["description"] += f"\n\n**{rosters['term']} rosters**"
        output["fields"] = []
        for team, label in ROSTER_TEAMS.items():
            players = rosters["teams"][team]
            lines = (["**Main roster**"] if players["substitutes"] else []) + players["main"]
            if players["substitutes"]:
                lines.extend(["", "**Substitutes**", *players["substitutes"]])
            output["fields"].append({"name": label, "value": "\n".join(lines)})
    return output


def resource_embeds(cfg, key, spec):
    cards = [embed(cfg, key, spec)]
    if key == "rules":
        fields = []
        for section in cfg["lab_rules"]:
            parts = [section.get("intro", "").format_map(cfg["links"]),
                     *(f"• {item}" for item in section["items"])]
            fields.append({"name": section["title"], "value": "\n".join(filter(None, parts)), "inline": False})
        cards.append({"title": "CSUCI Esports Lab Rules", "color": 0x14806F, "fields": fields})
    return cards
