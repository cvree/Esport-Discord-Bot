"""Read-only planning, approved staging writes, and independent verification."""

import argparse
import base64
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, UTC
from functools import partial
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.parse import quote

from src.credentials import load_token
from src.model import (ALLOWED_MENTIONS, ARCHIVE_STAFF, BUILDER, EMOJI_TYPES, EVERYONE, GUILD, LOGO, P, PICKER_BOT, ROLE_BITS,
                       ROOT, SNOWFLAKE, TICKET_BOT, PRIVATE, VOLUNTEER_BOT, POST, bits, channel_map, digest, emoji_assets, load_config, overwrites,
                       read_json, save_json)
from src.media_library import LIBRARY, MARKER as MEDIA_MARKER, load_library
from src.resources import COMMUNITY_POSTS, GAME_CHAT, GAME_MARKS, ROSTER_TEAMS, ROSTER_STYLES, TEAM_SERVERS, TEAM_SHOWCASES, art_path, channel_intro_posts, resource_embeds, resources
from src.role_picker import PICKER_KEY, PICKER_ROLE, panel_options
from src.rest import APIError, Rest
from src.volunteers import ALERTS, INTERESTS

BASE = f"/guilds/{GUILD}"
BLUEPRINT = ROOT / "preview" / "offline-plan.json"
LIVE = ROOT / ".local" / "live-plan.json"
EMOJI_LIVE = ROOT / ".local" / "emoji-plan.json"
SUPPORT_LIVE = ROOT / ".local" / "support-plan.json"
PRESENTATION_LIVE = ROOT / ".local" / "presentation-plan.json"
MEDIA_VOLUNTEERS_LIVE = ROOT / ".local" / "media-volunteers-plan.json"
STAFF_STRUCTURE_LIVE = ROOT / ".local" / "staff-structure-plan.json"
JOIN_LIVE = ROOT / ".local" / "join-the-club-plan.json"
COMPETITIVE_LIVE = ROOT / ".local" / "competitive-rosters-plan.json"
COPY_LIVE = ROOT / ".local" / "channel-copy-plan.json"
POLISH_LIVE = ROOT / ".local" / "visual-polish-plan.json"
CHANNEL_INTROS_LIVE = ROOT / ".local" / "channel-intros-plan.json"
COMMUNITY_LIVE = ROOT / ".local" / "community-plan.json"
ROLE_PICKER_LIVE = ROOT / ".local" / "role-picker-plan.json"
MODERATION_LIVE = ROOT / ".local" / "moderation-plan.json"
JOCKIE_MUSIC = "411916947773587456"
WELCOME_SWAP = "welcome-channel-swap"
SUPPRESS_JOIN_NOTICES = (1 << 0) | (1 << 3)
STAFF_MODERATION_CHANNELS = ("moderation-alerts", "club-help-alerts", "moderation-logs", "bot-management")
RETIRED_ACTIVITIES = ("bot-commands", "trivia")
PRESENTATION_RESOURCES = ("esports-servers", "team-information", "staff-announcements")
PRESENTATION_PROMPTS = {"What games are you interested in?", "More games",
                        "What brings you to CSUCI Esports?", "What updates would you like?"}
PRESENTATION_ACCENTS = {"president", "officer", "moderator", "esports-staff", "verified-club-member"}
STAFF_TAG_ICONS = {"Agenda": "📋", "Discussion": "💬", "Decisions": "📌", "Action Items": "✅"}
TEAM_INVITES = ROOT / ".local" / "team-invites.json"
TEAM_ROSTERS = ROOT / ".local" / "team-rosters.json"
STREAMCORD = "375805687529209857"
STREAMCORD_POSTING = bits("view", "send", "embed", "attach", "external_emoji")
MANUAL = ["Rules Screening", "Server Guide: point the lounge task to #lounge-info and show #socials in the channel list",
          "Moderator 2FA", "Raid alerts and security review", "Officer and roster role assignment",
          "Social feed authorization", "Mobile and non-admin acceptance"]
POLISH_POSTS = ("welcome", PICKER_KEY, "join-the-club", "rules", "resources", "meet-the-crew",
                "faq", *GAME_CHAT)
JOIN_POSTS = ("join-the-club",)
COMPETITIVE_POSTS = ("meet-the-crew", "team-information", "resources", "esports-servers", "bulletin-board")
COPY_POSTS = ("resources", "meet-the-crew", *COMMUNITY_POSTS, *GAME_CHAT)
RSVP_ACCESS = bits("view", "send", "embed", "history", "react")
TYPE = {0: "text", 2: "voice", 4: "category", 5: "announcement", 15: "forum"}
LEGACY_RESOURCE_EXCLUSIONS = {
    "esports-servers", "music-voice", "music-requests", "club-collaborating", "esports-staff",
    "staff-meetings", "staff-vc", "media-planning", "media-drafts", "club-photos",
}
INVITE_PATTERN = r"(?i)(?:discord\.gg/|discord(?:app)?\.com/invite/)[a-z0-9-]+"
GIVEAWAY_RULE = "CSUCI · Giveaway and reward scams"
REWARDS = r"(?:nitro|robux|v[\s-]*bucks|steam\s+(?:wallet|gift\s*cards?)|gift\s*cards?)"
PROMO_LINK = r"(?:https?://|www\.)\S+"
GIVEAWAY_PATTERNS = (
    rf"(?is)\b(?:free|claim(?:\s+your)?)\s+(?:discord\s+)?{REWARDS}\b.{{0,120}}{PROMO_LINK}",
    rf"(?is)\bfree\s+(?:discord\s+)?{REWARDS}\b.{{0,80}}\b(?:dm\s+me|claim\s+now)\b",
    rf"(?is)\b(?:claim|redeem|verify|enter)\b.{{0,70}}\bgiveaways?\b.{{0,100}}{PROMO_LINK}",
    rf"(?is)\bgiveaways?\b.{{0,70}}\b(?:claim|redeem|verify|enter)\b.{{0,100}}{PROMO_LINK}",
    rf"(?is)\b(?:you(?:'ve|\s+have)?\s+won|you(?:'re|\s+are)\s+(?:a|the)\s+winner)\b.{{0,100}}{PROMO_LINK}",
)


def load_team_invites(path=TEAM_INVITES):
    if not path.is_file():
        raise ValueError("Save the two team links in .local/team-invites.json before a connected run.")
    invites = read_json(path)
    if (not isinstance(invites, dict) or not TEAM_SERVERS.keys() <= invites.keys() <= (TEAM_SERVERS.keys() | {"tabletop"})
            or any(not isinstance(url, str) or not re.fullmatch(r"https://discord\.gg/[A-Za-z0-9-]+", url)
                   for url in invites.values())):
        raise ValueError("Use the two approved discord.gg links in .local/team-invites.json.")
    return invites


def invite_references(invites):
    return {url: f"@team-invite:{key}:{hashlib.sha256(url.encode()).hexdigest()}"
            for key, url in invites.items()}


def load_team_rosters(path=TEAM_ROSTERS):
    if not path.is_file():
        raise ValueError("Save the approved lineups in .local/team-rosters.json before a connected run.")
    roster = read_json(path)
    if not isinstance(roster, dict):
        raise ValueError("Use a JSON object for the lineup file.")
    teams = roster.get("teams", {})
    term = roster.get("term")
    if (not isinstance(teams, dict) or set(teams) != ROSTER_TEAMS.keys()
            or not isinstance(term, str) or not re.fullmatch(r"(?:Fall|Spring) 20\d{2}", term)):
        raise ValueError("Use the three team keys and a semester in the lineup file.")
    for team in teams.values():
        if not isinstance(team, dict):
            raise ValueError("Organize each lineup into main and substitutes lists.")
        for group in ("main", "substitutes"):
            rows = team.get(group)
            if (not isinstance(rows, list) or (group == "main" and not rows)
                    or any(not isinstance(row, str) or not re.fullmatch(r"[^\r\n@<>]{1,100}", row) for row in rows)
                    or len("\n".join(rows)) > 480):
                raise ValueError("Use short lines of plain text without mentions in the lineup file.")
    return roster


def roster_placeholders(rosters):
    fingerprint = digest(rosters)[:16]
    slots = {}
    teams = {}
    for team, lineup in rosters["teams"].items():
        masked = {}
        for group in ("main", "substitutes"):
            placeholders = [f"@roster:{team}:{group}:{index}:{fingerprint}"
                            for index in range(1, len(lineup[group]) + 1)]
            slots.update(zip(placeholders, lineup[group], strict=True))
            masked[group] = placeholders
        teams[team] = masked
    return {"term": rosters["term"], "teams": teams}, slots


def log(event, **data):
    path = ROOT / "logs/deployment.jsonl"
    path.parent.mkdir(exist_ok=True)
    with path.open("a", encoding="utf-8") as file:
        file.write(json.dumps({"at": datetime.now(UTC).isoformat(), "event": event, **data}) + "\n")


def empty_snapshot():
    return {"guild": {"id": GUILD, "name": "Offline model", "features": []},
            "roles": [{"id": GUILD, "name": "@everyone", "permissions": "0"}],
            "channels": [], "rules": [], "emojis": [], "stickers": [],
            "onboarding": {}, "messages": {}, "widget": {"enabled": False}, "invites": 0}


def normalize(field, value):
    if field == "permission_overwrites":
        return sorted((str(x["id"]), int(x["type"]), int(x["allow"]), int(x["deny"]))
                      for x in value or [])
    if field == "available_tags":
        return [(x["name"], x.get("moderated", False), x.get("emoji_id"), x.get("emoji_name")) for x in value or []]
    if field == "actions":
        return sorted((x["type"], (x.get("metadata") or {}).get("channel_id"),
                       (x.get("metadata") or {}).get("custom_message")) for x in value or [])
    if field == "features":
        return sorted(value or [])
    return value


def patch_fields(existing, desired):
    return {key: value for key, value in desired.items()
            if normalize(key, existing.get(key)) != normalize(key, value)}


def choose(rows, name, test=lambda row: True):
    matches = [row for row in rows if row["name"] == name]
    if len(matches) > 1 or (matches and not test(matches[0])):
        raise ValueError(f"Resolve the existing duplicate, managed role or incompatible object named {name!r}.")
    return matches[0] if matches else None


def jockie_member_overwrite(key, kind):
    if key == "music-voice":
        allow, deny = bits("view", "connect", "speak"), 0
    elif key == "music-requests":
        allow, deny = bits("view", "send", "history", "embed", "attach", "react"), 0
    elif kind == 2:
        allow, deny = 0, P["connect"]
    else:
        return None
    return {"id": JOCKIE_MUSIC, "type": 1, "allow": str(allow), "deny": str(deny)}


def find_channel(rows, spec):
    name, kind = spec["name"], spec["type"]
    compatible = lambda row: row["type"] == kind or kind == 5 and row["type"] == 0
    current = choose(rows, name, compatible)
    previous_name = spec.get("previous_name")
    previous = choose(rows, previous_name, compatible) if previous_name else None
    if current and previous:
        raise ValueError(f"Review the existing #{previous_name} and #{name} before merging.")
    return current or previous


def role_rank(role):
    # Discord treats the older role as higher when positions tie.
    return role["position"], -int(role["id"])


def inspect_guild(rest, cfg):
    user = rest.request("GET", "/users/@me")
    if user.get("id") != BUILDER or not user.get("bot"):
        raise ValueError("The credential is not for the staging builder application.")
    guild = rest.request("GET", BASE)
    if guild["id"] != GUILD or guild["name"] != cfg["name"]:
        raise ValueError("Discord returned an unexpected staging-server ID or name.")
    if "DISCOVERABLE" in guild["features"] or guild.get("vanity_url_code"):
        raise ValueError("The target must be private before building.")
    return guild


def inspect_emojis(rest, cfg):
    return {"guild": inspect_guild(rest, cfg),
            "emojis": rest.request("GET", BASE + "/emojis"),
            "onboarding": rest.request("GET", BASE + "/onboarding")}


def inspect_support(rest, cfg):
    guild = inspect_guild(rest, cfg)
    dolphin = cfg["dolphin_id"]
    member = rest.request("GET", BASE + f"/members/{dolphin}")
    if member["user"]["id"] != dolphin or not member["user"].get("bot"):
        raise ValueError("Install the separate DOLPHIN bot before changing ticket access.")
    return {"guild": guild, "roles": rest.request("GET", BASE + "/roles"),
            "channels": rest.request("GET", BASE + "/channels"),
            "onboarding": rest.request("GET", BASE + "/onboarding")}


def inspect_presentation(rest, cfg):
    guild = inspect_guild(rest, cfg)
    channels = rest.request("GET", BASE + "/channels")
    roles = rest.request("GET", BASE + "/roles")
    member = rest.request("GET", BASE + f"/members/{BUILDER}")
    highest = max((role_rank(role) for role in roles if role["id"] in member["roles"]), default=(0, 0))
    onboarding = rest.request("GET", BASE + "/onboarding")
    selected = {channel for prompt in onboarding["prompts"] for option in prompt["options"]
                for channel in option["channel_ids"]}
    unknown = (selected | set(onboarding["default_channel_ids"])) - {row["id"] for row in channels}
    deleted = []
    for channel in sorted(unknown):
        try:
            rest.request("GET", f"/channels/{channel}")
        except APIError as error:
            if error.status != 404 or error.code != 10003:
                raise
            deleted.append(channel)
    return {"guild": guild, "channels": channels,
            "roles": roles, "builder_role_rank": highest, "deleted_onboarding_channels": deleted,
            "emojis": rest.request("GET", BASE + "/emojis"),
            "onboarding": onboarding,
            "messages": inspect_messages(rest, cfg, channels, PRESENTATION_RESOURCES)}


def intro_channels(cfg, rows):
    matched = {key: found for key, spec in channel_map(cfg).items() if (found := find_channel(rows, spec))}
    games_name = next(category["name"] for category in cfg["categories"] if category["key"] == "games")
    games = choose(rows, games_name, lambda row: row["type"] == 4)
    if games:
        text_channels = [row for row in rows if row.get("parent_id") == games["id"] and row["type"] == 0]
        matched.update({row["name"]: row for row in text_channels if row["name"] in GAME_CHAT})
    return matched


def inspect_staff_structure(rest, cfg):
    guild = inspect_guild(rest, cfg)
    channels = rest.request("GET", BASE + "/channels")
    roles = rest.request("GET", BASE + "/roles")
    live_names = {row["name"]: row for row in channels}
    active = rest.request("GET", BASE + "/threads/active")["threads"]
    retired = {}
    for key in RETIRED_ACTIVITIES:
        if key not in live_names:
            continue
        channel = live_names[key]
        cid = channel["id"]
        if (any(thread["parent_id"] == cid for thread in active)
                or rest.request("GET", f"/channels/{cid}/threads/archived/public?limit=2")["threads"]
                or rest.request("GET", f"/channels/{cid}/threads/archived/private?limit=2")["threads"]):
            raise ValueError(f"Review the threads in #{key} before deleting it.")
        messages = rest.request("GET", f"/channels/{cid}/messages?limit=100")
        if len(messages) == 100:
            raise ValueError(f"Review the history in #{key} before deleting it.")
        retired[key] = {"messages": len(messages),
                        "member_messages": sum(not m["author"].get("bot", False) for m in messages),
                        "latest": messages[0]["id"] if messages else None}
    jockie_roles = rest.request("GET", BASE + f"/members/{JOCKIE_MUSIC}")["roles"] if jockie_installed(rest) else []
    builder = rest.request("GET", BASE + f"/members/{BUILDER}")
    return {"guild": guild, "channels": channels, "roles": roles, "retired": retired,
            "jockie_roles": jockie_roles,
            "builder_role_rank": max((role_rank(r) for r in roles if r["id"] in builder["roles"]), default=(0, 0)),
            "onboarding": rest.request("GET", BASE + "/onboarding"),
            "widget": rest.request("GET", BASE + "/widget"),
            "automod_count": sum(rule["enabled"] for rule in rest.request("GET", BASE + "/auto-moderation/rules"))}


def inspect_resource_update(rest, cfg, keys):
    guild = inspect_guild(rest, cfg)
    channels = rest.request("GET", BASE + "/channels")
    return {"guild": guild, "channels": channels, "messages": inspect_messages(rest, cfg, channels, keys),
            "emojis": rest.request("GET", BASE + "/emojis")}


def inspect_media_volunteers(rest, cfg):
    guild = inspect_guild(rest, cfg)
    channels = rest.request("GET", BASE + "/channels")
    media = find_channel(channels, channel_map(cfg)["media-assets"])
    if media is None:
        raise ValueError("Find the existing #media-assets channel before importing files.")
    posts = {}
    before = ""
    for _ in range(20):
        batch = rest.request("GET", f"/channels/{media['id']}/messages?limit=100" + before)
        for message in batch:
            if message["author"]["id"] != BUILDER:
                continue
            for card in message.get("embeds", []):
                if card.get("footer", {}).get("text", "").startswith(MEDIA_MARKER):
                    title = card["title"]
                    if title in posts:
                        raise ValueError("Review the duplicate media library captions.")
                    posts[title] = {"id": message["id"], "description": card.get("description"),
                                    "group": card["footer"]["text"].removeprefix(MEDIA_MARKER),
                                    "attachments": [(a["filename"], a["size"]) for a in message["attachments"]]}
        if len(batch) < 100:
            break
        before = f"&before={batch[-1]['id']}"
    else:
        raise ValueError("Review older media library posts before adding more attachments.")
    member = rest.request("GET", BASE + f"/members/{cfg['dolphin_id']}")
    if member["user"]["id"] != cfg["dolphin_id"] or not member["user"].get("bot"):
        raise ValueError("Use the existing DOLPHIN bot for the volunteer picker.")
    return {"guild": guild, "channels": channels, "media_posts": posts, "member_roles": member["roles"],
            "roles": rest.request("GET", BASE + "/roles")}


def inspect_channel_copy(rest, cfg):
    guild = inspect_guild(rest, cfg)
    channels = rest.request("GET", BASE + "/channels")
    matched = intro_channels(cfg, channels)
    return {"guild": guild, "channels": channels, "emojis": rest.request("GET", BASE + "/emojis"),
            "messages": {key: inspect_channel_messages(rest, matched[key], (key,))
                         for key in COPY_POSTS if key in matched}}


def inspect_visual_polish(rest, cfg):
    guild = inspect_guild(rest, cfg)
    channels = rest.request("GET", BASE + "/channels")
    matched = intro_channels(cfg, channels)
    start = choose(channels, "Start Here", lambda row: row["type"] == 4)
    if not start or any(matched.get(key, {}).get("parent_id") != start["id"]
                        for key in POLISH_POSTS if key not in GAME_CHAT):
        raise ValueError("The Start Here channels must match the reviewed staging layout.")
    dolphin = cfg["dolphin_id"]
    member = rest.request("GET", BASE + f"/members/{dolphin}")
    if member["user"]["id"] != dolphin or not member["user"].get("bot"):
        raise ValueError("The existing DOLPHIN app must be installed before the RSVP change.")
    messages = {key: inspect_channel_messages(rest, matched[key], (key,))
                for key in POLISH_POSTS if key in matched}
    return {"guild": guild, "channels": channels, "messages": messages,
            "roles": rest.request("GET", BASE + "/roles"),
            "emojis": rest.request("GET", BASE + "/emojis")}


def inspect_channel_intros(rest, cfg):
    guild = inspect_guild(rest, cfg)
    channels = rest.request("GET", BASE + "/channels")
    configured = channel_map(cfg)
    active = rest.request("GET", BASE + "/threads/active")["threads"]
    forums = {}
    for key, spec in configured.items():
        if spec["type"] != 15 or not (forum := find_channel(channels, spec)):
            continue
        threads = [row for row in active if row["parent_id"] == forum["id"]]
        before = ""
        while not any(row["name"] == forum_guide_name(spec) and row["owner_id"] == BUILDER for row in threads):
            page = rest.request("GET", f"/channels/{forum['id']}/threads/archived/public?limit=100" + before)
            threads.extend(page["threads"])
            if not page["has_more"] or not page["threads"]:
                break
            cursor = quote(page["threads"][-1]["thread_metadata"]["archive_timestamp"], safe="")
            if before == f"&before={cursor}":
                raise ValueError(f"Discord repeated the archived thread list for #{spec['name']}.")
            before = f"&before={cursor}"
        forums[key] = [row for row in threads if row["owner_id"] == BUILDER and row["name"] == forum_guide_name(spec)]
        for thread in forums[key]:
            thread_id = thread["id"]
            starter = rest.request("GET", f"/channels/{thread_id}/messages/{thread_id}")
            if starter["author"]["id"] != BUILDER:
                raise ValueError(f"Review the starter message in #{spec['name']} before updating the artwork.")
            thread["starter_embeds"] = starter.get("embeds", [])
    posts = channel_intro_posts(cfg)
    messages = {key: inspect_channel_messages(rest, channel, (key,))
                for key, channel in intro_channels(cfg, channels).items() if key in posts}
    return {"guild": guild, "channels": channels,
            "messages": messages, "forums": forums, "emojis": rest.request("GET", BASE + "/emojis")}


def forum_guide_name(spec):
    return f"Start here · {spec['name'].replace('-', ' ').title()}"


def welcome_pair(guild, channels):
    landing = next((channel for channel in channels if channel["id"] == guild.get("system_channel_id")), None)
    if not landing or landing["type"] != 0 or landing["name"] not in ("general", "welcome"):
        raise ValueError("The server’s join channel must be the existing #general or #welcome to swap them safely.")
    chat = [channel for channel in channels if channel["type"] == 0 and channel["id"] != landing["id"]
            and channel["name"] in ("general", "welcome", WELCOME_SWAP)]
    if len(chat) != 1:
        raise ValueError("Find the two existing welcome and general channels before swapping them.")
    return landing, chat[0]


def inspect_community(rest, cfg):
    guild = inspect_guild(rest, cfg)
    channels = rest.request("GET", BASE + "/channels")
    roles = rest.request("GET", BASE + "/roles")
    landing, chat = welcome_pair(guild, channels)
    keys = ("music-requests", "music-voice",
            *(spec["key"] for spec in channel_map(cfg).values() if spec["type"] == 2 and "practice" in spec["key"]))
    messages = inspect_messages(rest, cfg, channels, keys)
    messages["welcome"] = inspect_channel_messages(rest, landing, ("general", "welcome"))
    messages["general"] = inspect_channel_messages(rest, chat, ("general", "welcome"))
    return {"guild": guild, "roles": roles, "channels": channels, "messages": messages,
            "music_bot_installed": jockie_installed(rest), "emojis": rest.request("GET", BASE + "/emojis")}


def inspect_role_picker(rest, cfg):
    snapshot = inspect_support(rest, cfg)
    snapshot["member_roles"] = rest.request("GET", BASE + f"/members/{cfg['dolphin_id']}")["roles"]
    snapshot["emojis"] = rest.request("GET", BASE + "/emojis")
    channels = snapshot["channels"]
    snapshot["messages"] = inspect_messages(rest, cfg, channels, ("welcome", "faq", PICKER_KEY))
    retiring = choose(channels, "looking-for-group", lambda row: row["type"] == 0)
    if retiring:
        posts = rest.request("GET", f"/channels/{retiring['id']}/messages?limit=100")
        snapshot["retiring_channel"] = {"id": retiring["id"], "posts": len(posts),
                                       "member_posts": sum(not p["author"].get("bot") for p in posts)}
    return snapshot


def inspect_moderation(rest, cfg):
    guild = inspect_guild(rest, cfg)
    channels = rest.request("GET", BASE + "/channels")
    roles = rest.request("GET", BASE + "/roles")
    installed = jockie_installed(rest)
    jockie_roles = rest.request("GET", BASE + f"/members/{JOCKIE_MUSIC}")["roles"] if installed else []
    return {"guild": guild, "channels": channels, "roles": roles, "jockie_roles": jockie_roles,
            "rules": rest.request("GET", BASE + "/auto-moderation/rules"),
            "messages": inspect_messages(rest, cfg, channels, ("rules",))}


def archive_overwrites(current, staff, *, grant_staff=False):
    by_id = {row["id"]: dict(row) for row in current}
    everyone = by_id.setdefault(GUILD, {"id": GUILD, "type": 0, "allow": "0", "deny": "0"})
    everyone.update(allow=str(int(everyone["allow"]) & ~P["view"]), deny=str(int(everyone["deny"]) | P["view"]))
    for rid, row in by_id.items():
        if rid != GUILD and (row["type"] != 0 or rid not in staff):
            row["allow"] = str(int(row["allow"]) & ~P["view"])
    if grant_staff:
        for rid in sorted(staff):
            row = by_id.setdefault(rid, {"id": rid, "type": 0, "allow": "0", "deny": "0"})
            row.update(allow=str(int(row["allow"]) | bits("view", "history")),
                       deny=str(int(row["deny"]) & ~bits("view", "history")))
    return [row for row in by_id.values() if int(row["allow"]) or int(row["deny"])]


def picker_scope_is_safe(roles, service_id, eligible_ids):
    ordered = sorted((row for row in roles if row["id"] != GUILD and not row.get("managed")), key=role_rank)
    cutoff = len(eligible_ids)
    return (len(ordered) > cutoff and ordered[cutoff]["id"] == service_id
            and {row["id"] for row in ordered[:cutoff]} == set(eligible_ids)
            and all(not row.get("managed") and int(row["permissions"]) == 0 for row in ordered[:cutoff]))


def picker_role_positions(roles, service_id, eligible):
    ordered = sorted((row for row in roles if row["id"] != GUILD), key=role_rank)
    moving = {*eligible, service_id}
    last = max(index for index, row in enumerate(ordered) if row["id"] in moving)
    low = ordered[:last + 1]
    protected = [row["id"] for row in low if row["id"] not in moving and not row.get("managed")]
    slots = [index for index, row in enumerate(low, 1) if not row.get("managed")]
    if not any(row["id"] == service_id for row in low):
        slots.append(len(low) + 1)
    return [{"id": role, "position": position}
            for role, position in zip([*eligible, service_id, *protected], slots, strict=True)]


def jockie_installed(rest):
    try:
        member = rest.request("GET", BASE + f"/members/{JOCKIE_MUSIC}")
    except APIError as error:
        if error.status == 404 and error.code == 10007:
            return False
        raise
    return member["user"]["id"] == JOCKIE_MUSIC and member["user"].get("bot", False)


def inspect(rest, cfg):
    guild = inspect_guild(rest, cfg)
    roles = rest.request("GET", BASE + "/roles")
    member = rest.request("GET", BASE + f"/members/{BUILDER}")
    bot_roles = [r for r in roles if r["id"] in member["roles"]]
    if not any(int(r["permissions"]) & P["admin"] for r in bot_roles):
        raise ValueError("Temporarily grant Administrator to the builder in the staging server.")
    highest = max(map(role_rank, bot_roles))
    for role in roles:
        managed_names = {spec["name"] for spec in cfg["roles"]}
        if role["name"] in managed_names and role_rank(role) >= highest:
            raise ValueError("Move the temporary builder role above all project roles.")
        if (role["name"] not in managed_names and role["id"] != GUILD
                and role["id"] not in member["roles"]
                and int(role["permissions"]) & sum(P[k] for k in ("admin", "guild", "roles", "channels", "invite", "webhooks", "mass_mention"))):
            raise ValueError(f"Review unmanaged elevated role {role['name']!r} before building.")
    channels = rest.request("GET", BASE + "/channels")
    view = {"guild": guild, "roles": roles, "channels": channels,
            "emojis": rest.request("GET", BASE + "/emojis"),
            "stickers": rest.request("GET", BASE + "/stickers"),
            "widget": rest.request("GET", BASE + "/widget"),
            "invites": len(rest.request("GET", BASE + "/invites")), "messages": {},
            "rules": rest.request("GET", BASE + "/auto-moderation/rules"),
            "onboarding": {}, "music_bot_installed": jockie_installed(rest)}
    if view["invites"]:
        raise ValueError("Revoke staging server invites in Discord before building; invite links stay out of backups.")
    try:
        view["onboarding"] = rest.request("GET", BASE + "/onboarding")
    except APIError as error:
        if error.status != 404 or "COMMUNITY" in guild["features"]:
            raise
    view["messages"] = inspect_messages(rest, cfg, channels, resources(cfg))
    return view


def inspect_messages(rest, cfg, channels, keys):
    specs = channel_map(cfg)
    messages = {}
    for key in keys:
        spec = specs[key]
        ch = find_channel(channels, spec)
        if not ch:
            continue
        messages[key] = inspect_channel_messages(rest, ch, (key,))
    return messages


def inspect_channel_messages(rest, channel, keys):
    prefixes = tuple(f"CSUCI resource · {key} · " for key in keys)
    markers = []
    before = ""
    for _ in range(20):
        batch = rest.request("GET", f"/channels/{channel['id']}/messages?limit=100" + before)
        markers.extend({"id": m["id"], "embeds": m.get("embeds", []), "components": m.get("components", [])}
                       for m in batch if m["author"]["id"] == BUILDER and any(
                           e.get("footer", {}).get("text", "").startswith(prefixes) for e in m.get("embeds", [])))
        if len(batch) < 100:
            return markers
        before = f"&before={batch[-1]['id']}"
    if not markers:
        raise ValueError(f"Review #{channel['name']} manually: no managed message found in 2,000 messages.")
    return markers


class Planner:
    def __init__(self, cfg, snapshot):
        game_names = {name for name, _ in GAME_MARKS.values()}
        game_emojis = {row["name"]: f"<:{row['name']}:{row['id']}>" for row in snapshot.get("emojis", [])
                       if row["name"] in game_names and row.get("available", True) and not row.get("roles")}
        self.cfg = dict(cfg, welcome_game_emojis=game_emojis)
        self.s = snapshot
        self.roles = {"everyone": GUILD}
        self.categories = {}
        self.channels = {}
        self.emojis = {}
        self.actions = []

    def add(self, label, method, route, body, *, capture=None, file=None, upload=None):
        action = dict(label=label, method=method, route=route, body=body)
        if capture:
            action["capture"] = capture
        if file:
            asset = ROOT / file
            action.update(file=file, sha256=hashlib.sha256(asset.read_bytes()).hexdigest(), upload=upload)
        self.actions.append(action)

    def roles_plan(self):
        current = self.s["roles"]
        everyone = next(row for row in current if row["id"] == GUILD)
        if int(everyone["permissions"]) != EVERYONE:
            self.add("Harden @everyone permissions", "PATCH", BASE + f"/roles/{GUILD}",
                     {"permissions": str(EVERYONE)})
        expected = []
        for spec in self.cfg["roles"]:
            key, name = spec["key"], spec["name"]
            found = choose(current, name, lambda row: not row.get("managed"))
            desired = {"name": name, "permissions": str(ROLE_BITS.get(key, 0)),
                       "hoist": spec.get("hoist", False), "mentionable": False}
            color = {"primary_color": spec["color"], "secondary_color": None, "tertiary_color": None}
            rid = found["id"] if found else f"@role:{key}"
            self.roles[key] = rid
            expected.append(rid)
            if found:
                changes = patch_fields(found, desired)
                if found.get("colors", {"primary_color": found.get("color", 0),
                                        "secondary_color": None, "tertiary_color": None}) != color:
                    changes["colors"] = color
                if changes:
                    self.add(f"Update role {name}", "PATCH", BASE + f"/roles/{rid}", changes)
            else:
                self.add(f"Create role {name}", "POST", BASE + "/roles",
                         dict(desired, colors=color), capture=rid)
        existing = sorted((r for r in current if r["id"] in expected), key=role_rank, reverse=True)
        # A new Discord role is placed at the bottom. Explicitly position any new role
        # that belongs in the middle and preserve the order of correctly placed roles.
        if [r["id"] for r in existing] != expected[:len(existing)]:
            self.add("Order the project role hierarchy", "PATCH", BASE + "/roles",
                     [{"id": rid, "position": i} for i, rid in enumerate(reversed(expected), 1)])

    def channel(self, spec, parent=None):
        key, name, kind = spec["key"], spec["name"], spec["type"]
        found = find_channel(self.s["channels"], spec)
        collection, ref = (self.categories, "category") if kind == 4 else (self.channels, "channel")
        cid = collection[key] = found["id"] if found else f"@{ref}:{key}"
        desired = {"name": name, "permission_overwrites": overwrites(spec["policy"], self.roles, kind)}
        if spec["policy"] == "ticket" and (dolphin := self.cfg.get("dolphin_id")):
            desired["permission_overwrites"].append({"id": dolphin, "type": 1,
                                                       "allow": str(TICKET_BOT), "deny": "0"})
        if key == ALERTS and (dolphin := self.cfg.get("dolphin_id")):
            desired["permission_overwrites"].append({"id": dolphin, "type": 1,
                                                       "allow": str(VOLUNTEER_BOT), "deny": "0"})
        if key in (PICKER_KEY, "media-planning") and (dolphin := self.cfg.get("dolphin_id")):
            desired["permission_overwrites"].append({"id": dolphin, "type": 1,
                                                       "allow": str(PICKER_BOT), "deny": "0"})
        if key == "event-announcements" and found and (dolphin := self.cfg.get("dolphin_id")):
            saved = next((row for row in found.get("permission_overwrites", [])
                          if row["id"] == dolphin and row["type"] == 1), None)
            if saved:
                desired["permission_overwrites"].append(saved)
        if key == "socials" and found:
            direct_access = {"id": STREAMCORD, "type": 1, "allow": str(STREAMCORD_POSTING), "deny": "0"}
            installed = any((role.get("tags") or {}).get("bot_id") == STREAMCORD for role in self.s["roles"])
            if installed and direct_access in found.get("permission_overwrites", []):
                desired["permission_overwrites"].append(direct_access)
        if kind == 2 and key in ("general-hangout", "gaming-lounge", "watch-party"):
            desired["permission_overwrites"] = [{"id": GUILD, "type": 0,
                                                  "allow": str(P["activities"]), "deny": "0"}]
        jockie = jockie_member_overwrite(key, kind)
        if jockie and self.s.get("music_bot_installed"):
            desired["permission_overwrites"].append(jockie)
        if kind != 4:
            desired["parent_id"] = parent
        if kind in (0, 5, 15):
            desired.update(topic=spec["topic"], nsfw=False)
        if kind == 15 and (key == "game-forum" or "tags" in spec):
            desired["available_tags"] = self.forum_tags(spec, found)
        if found:
            changes = patch_fields(found, desired)
            if found["type"] != kind:
                changes["type"] = kind
            if changes:
                self.add(f"Update {TYPE[kind]} {name}", "PATCH", f"/channels/{cid}", changes)
        else:
            self.add(f"Create {TYPE[kind]} {name}", "POST", BASE + "/channels",
                     dict(desired, type=kind), capture=cid)

    def forum_tags(self, spec, found):
        previous = {tag["name"]: tag for tag in (found or {}).get("available_tags", [])}
        names = spec.get("tags", [])
        icons = {name: {"emoji_id": None, "emoji_name": icon} for name, icon in STAFF_TAG_ICONS.items()}
        if spec["key"] == "game-forum":
            names = [game["name"] for game in self.cfg["games"]]
            options = {o["title"]: o for p in self.cfg["onboarding"]["prompts"] for o in p["options"]}
            icons = {}
            for name in names:
                emoji = self.option_emoji(options[name])
                icons[name] = {"emoji_id": emoji["emoji_id"],
                               "emoji_name": None if emoji["emoji_id"] else emoji["emoji_name"]}
        tags = [dict(previous.get(name, {"name": name, "moderated": False}), **icons.get(name, {}))
                for name in names]
        tags.extend(tag for name, tag in previous.items() if name not in names)
        if len(tags) > 20:
            raise ValueError(f"Review #{spec['name']} before adding more than 20 tags.")
        return tags

    def guild_plan(self):
        guild = self.s["guild"]
        features = set(guild["features"]) | {"COMMUNITY"}
        body = {"features": sorted(features), "verification_level": max(guild.get("verification_level", 0), 2),
                "explicit_content_filter": 2, "default_message_notifications": 1,
                "rules_channel_id": self.channels["rules"],
                "system_channel_id": self.channels["welcome"],
                "system_channel_flags": guild.get("system_channel_flags", 0) & ~SUPPRESS_JOIN_NOTICES,
                "public_updates_channel_id": self.channels["officer-hub"],
                "safety_alerts_channel_id": self.channels["moderation-alerts"],
                "description": self.cfg["description"]}
        changes = patch_fields(guild, body)
        if "features" in changes:
            # Discord manages other guild features. Adding Community is the only feature change.
            changes["features"] = sorted(features)
        if changes:
            self.add("Configure Community, alert routing and safety settings", "PATCH", BASE, changes)
        if self.s["widget"].get("enabled"):
            self.add("Disable the public guild widget", "PATCH", BASE + "/widget", {"enabled": False})

    def positions(self):
        found = {c["id"]: c for c in self.s["channels"]}
        sections = [(list(self.categories.values()), 1)]
        for cat in self.cfg["categories"]:
            sections.extend(([self.channels[c["key"]] for c in cat["channels"]
                              if (c["type"] == 2) == voice], 0) for voice in (False, True))
        changes = []
        for ids, offset in sections:
            present = [found[cid] for cid in ids if cid in found]
            order = sorted(present, key=lambda c: (c["position"], int(c["id"])))
            if [c["id"] for c in order] != ids:
                changes.extend({"id": cid, "position": idx}
                               for idx, cid in enumerate(ids, offset))
        if changes:
            self.add("Order categories and channels", "PATCH", BASE + "/channels", changes)

    def onboarding(self):
        old = self.s["onboarding"]
        spec = self.cfg["onboarding"]
        prompts = []
        old_prompts = {p["title"]: p for p in old.get("prompts", [])}
        for i, question in enumerate(spec["prompts"], 1):
            previous = old_prompts.get(question["title"], {})
            old_options = {o["title"]: o for o in previous.get("options", [])}
            opts = []
            for j, opt in enumerate(question["options"], 1):
                existing = old_options.get(opt["title"], {})
                opts.append({"id": existing.get("id", str(100000000000000000 + i * 100 + j)), "title": opt["title"],
                             "description": opt["description"], **self.option_emoji(opt),
                             "channel_ids": [self.channels[c] for c in opt["channels"]],
                             "role_ids": [self.roles[r] for r in opt["roles"]]})
            prompts.append(dict(question, id=previous.get("id", str(100000000000000000 + i * 100)),
                                type=0, options=opts))
        desired = {"enabled": True, "mode": 0, "prompts": prompts,
                   "default_channel_ids": [self.channels[key] for key in spec["defaults"]]}
        if normalize_onboarding(old) != normalize_onboarding(desired):
            self.add("Set the native Onboarding questions and defaults", "PUT", BASE + "/onboarding", desired)

    def build_support_update(self):
        live_channels = self.s["channels"]
        for role in self.cfg["roles"]:
            if row := choose(self.s["roles"], role["name"]):
                self.roles[role["key"]] = row["id"]
        specs = channel_map(self.cfg)
        keys = ("get-help", "marketing-planning", "media-team", "lounge-information", "outdated-club-info")
        for key in (*keys, "game-night-chat"):
            if not find_channel(live_channels, specs[key]):
                raise ValueError(f"Could not locate the existing #{specs[key]['name']}. Review its name before the move.")
        active = self.s["onboarding"]
        night = find_channel(live_channels, specs["game-night-chat"])
        if active["enabled"] and night["id"] not in active["default_channel_ids"]:
            desired = onboarding_settings(active)
            desired["default_channel_ids"] = [*desired["default_channel_ids"], night["id"]]
            self.add("Add #game-night-chat to default Onboarding channels", "PUT", BASE + "/onboarding", desired)

        categories = {item["key"]: item for item in self.cfg["categories"]}
        for key in ("support", "media-making"):
            category = find_channel(live_channels, dict(categories[key], type=4))
            if not category:
                raise ValueError(f"Could not locate the existing {categories[key]['name']} category.")
            self.categories[key] = category["id"]
        self.channel(dict(categories["archive"], type=4))
        archive_id = self.categories["archive"]
        for key, parent in zip(keys, ("support", "media-making", "media-making", "archive", "archive"), strict=True):
            self.channel(specs[key], self.categories[parent])
        other_positions = [ch["position"] for ch in live_channels if ch["type"] == 4 and ch["id"] != archive_id]
        archive = next((ch for ch in live_channels if ch["id"] == archive_id), None)
        if archive is None or archive["position"] <= max(other_positions):
            self.add("Move Archive below the other categories", "PATCH", BASE + "/channels",
                     [{"id": archive_id, "position": max(other_positions) + 1}])
        info = {"mode": "connected-support-update", "guild_id": GUILD, "icon_hash": self.s["guild"].get("icon"),
                "actions": self.actions, "activation": "DOLPHIN posts its ticket button in #get-help after restart."}
        return dict(info, approval=digest(info))

    def build_presentation_update(self):
        live = self.s["channels"]
        color_blocked = []
        for spec in self.cfg["roles"]:
            row = choose(self.s["roles"], spec["name"], lambda item: not item.get("managed"))
            if row is None:
                continue
            self.roles[spec["key"]] = row["id"]
            if spec["kind"] not in ("game", "team") and spec["key"] not in PRESENTATION_ACCENTS:
                continue
            primary = row.get("colors", {}).get("primary_color", row.get("color", 0))
            if primary != spec["color"]:
                highest = self.s.get("builder_role_rank")
                if highest is not None and role_rank(row) >= highest:
                    color_blocked.append(spec["name"])
                    continue
                colors = dict(row.get("colors") or {}, primary_color=spec["color"])
                self.add(f"Update color for {spec['name']}", "PATCH", BASE + f"/roles/{row['id']}", {"colors": colors})

        for emoji in self.s["emojis"]:
            if emoji.get("available", True) and emoji["name"].startswith("game_"):
                self.emojis[emoji["name"]] = {"emoji_id": emoji["id"], "emoji_name": emoji["name"],
                                              "emoji_animated": emoji.get("animated", False)}
        specs = channel_map(self.cfg)
        for key in ("staff-meetings", "esports-servers", "team-information", "tryouts"):
            found = find_channel(live, specs[key])
            if not found:
                raise ValueError(f"Find the existing #{specs[key]['name']} before applying the presentation update.")
            self.channels[key] = found["id"]
        officers = choose(live, "Officers and Staff", lambda channel: channel["type"] == 4)
        if not officers:
            raise ValueError("Find the existing Officers and Staff category before applying the update.")
        self.channel(specs["staff-meetings"], officers["id"])
        self.channel(specs["staff-announcements"], officers["id"])
        forum = find_channel(live, specs["game-forum"])
        if forum:
            tags = self.forum_tags(specs["game-forum"], forum)
            changes = patch_fields(forum, {"available_tags": tags})
            if changes:
                self.add("Add icons to the existing game forum tags", "PATCH", f"/channels/{forum['id']}", changes)
        self.messages(PRESENTATION_RESOURCES)
        self.presentation_onboarding()
        info = {"mode": "connected-presentation-update", "guild_id": GUILD,
                "icon_hash": self.s["guild"].get("icon"), "actions": self.actions, "blocked_role_colors": color_blocked}
        return dict(info, approval=digest(info))

    def presentation_onboarding(self):
        current = self.s["onboarding"]
        desired = onboarding_settings(current)
        deleted = set(self.s.get("deleted_onboarding_channels", []))
        desired["default_channel_ids"] = [channel for channel in desired["default_channel_ids"] if channel not in deleted]
        channels = channel_map(self.cfg)
        configured = {(p["title"], o["title"]): o for p in self.cfg["onboarding"]["prompts"]
                      if p["title"] in PRESENTATION_PROMPTS for o in p["options"]}
        for prompt in desired["prompts"]:
            for option in prompt["options"]:
                lost_channel = any(channel in deleted for channel in option["channel_ids"])
                option["channel_ids"] = [channel for channel in option["channel_ids"] if channel not in deleted]
                spec = configured.get((prompt["title"], option["title"]))
                if spec:
                    custom = spec.get("custom_emoji")
                    if custom and custom not in self.emojis:
                        raise ValueError(f"Find the existing {custom} emoji before changing onboarding.")
                    option.update(self.option_emoji(spec))
                if lost_channel and not (option["channel_ids"] or option["role_ids"]):
                    replacements = [find_channel(self.s["channels"], channels[key])
                                    for key in (spec or {}).get("channels", []) if channels[key]["policy"] == "talk"]
                    option["channel_ids"] = [channel["id"] for channel in replacements if channel]
                    if not option["channel_ids"]:
                        raise ValueError(f"Choose a live public channel for {option['title']} before updating onboarding.")
        if normalize_onboarding(current) != normalize_onboarding(desired):
            label = "Refresh icons and clear deleted channel references" if deleted else "Refresh game and information icons in Channels & Roles"
            self.add(label, "PUT", BASE + "/onboarding", desired)

    def automod(self, *, giveaways_only=False):
        giveaway = (GIVEAWAY_RULE, 1, {"regex_patterns": list(GIVEAWAY_PATTERNS)})
        settings = [giveaway] if giveaways_only else [("CSUCI · Discord invite ads", 1, {"regex_patterns": [INVITE_PATTERN]}),
                                        ("CSUCI · Spam content", 3, {}),
                                        ("CSUCI · Harassment presets", 4, {"presets": [2, 3]}),
                                        ("CSUCI · Mention spam", 5, {"mention_total_limit": 5,
                                                                     "mention_raid_protection_enabled": True}), giveaway]
        for name, trigger, metadata in settings:
            current = self.s["rules"]
            match = choose(current, name)
            if match is None and trigger != 1:
                same_type = [r for r in current if r["trigger_type"] == trigger]
                if len(same_type) == 1:
                    match = same_type[0]
                elif same_type:
                    raise ValueError(f"Resolve overlapping AutoMod rules before configuring {name}.")
            if match and match["trigger_type"] != trigger:
                raise ValueError(f"AutoMod rule {name} has an incompatible trigger.")
            block = {"type": 1}
            if name == GIVEAWAY_RULE:
                block["metadata"] = {"custom_message": "Ask a club officer before posting a giveaway or promotion."}
            elif trigger == 1:
                block["metadata"] = {"custom_message": "Ask an officer before sharing a Discord invite. Team links are in #esports-servers."}
            exempt = [self.channels["event-announcements"]] if name == GIVEAWAY_RULE else []
            desired = {"name": name, "enabled": True, "event_type": 1, "trigger_metadata": metadata,
                       "actions": [block, {"type": 2, "metadata":
                                                 {"channel_id": self.channels["moderation-alerts"]}}],
                       "exempt_roles": [], "exempt_channels": exempt}
            if match:
                changes = patch_fields(match, desired)
                changes.pop("trigger_metadata", None)
                if any(match.get("trigger_metadata", {}).get(k) != v for k, v in metadata.items()):
                    changes["trigger_metadata"] = metadata
                if changes:
                    self.add(f"Configure {name}", "PATCH", BASE + f"/auto-moderation/rules/{match['id']}", changes)
            else:
                self.add(f"Create {name}", "POST", BASE + "/auto-moderation/rules", dict(desired, trigger_type=trigger))

    def option_emoji(self, option):
        emoji = self.emojis.get(option.get("custom_emoji"))
        return emoji or {"emoji_id": None, "emoji_name": option["emoji"], "emoji_animated": False}

    def plan_emojis(self, *, supplied_only=False):
        used = Counter(bool(emoji.get("animated")) for emoji in self.s["emojis"])
        limit = (50, 100, 150, 250)[self.s["guild"].get("premium_tier", 0)]
        for name, file in emoji_assets().items():
            if supplied_only and name.startswith("dolphin_"):
                continue
            current = choose(self.s["emojis"], name)
            animated = file.suffix == ".gif"
            if current is None:
                used[animated] += 1
                if used[animated] > limit:
                    raise ValueError("There are too few free server emoji slots for this update.")
                emoji_id = f"@emoji:{name}"
                self.add(f"Upload emoji {name}", "POST", BASE + "/emojis", {"name": name},
                         capture=emoji_id, file=str(file.relative_to(ROOT)), upload="emoji")
            else:
                if current.get("available") is False or bool(current.get("animated")) != animated:
                    raise ValueError(f"Review the existing emoji {name} before updating Discord.")
                emoji_id = current["id"]
            self.emojis[name] = {"emoji_id": emoji_id, "emoji_name": name, "emoji_animated": animated}

    def build_emoji_update(self):
        self.plan_emojis(supplied_only=True)
        onboarding = self.s["onboarding"]
        desired = {key: onboarding[key] for key in ("enabled", "mode", "default_channel_ids")}
        replacements = {(prompt["title"], option["title"]): option
                        for prompt in self.cfg["onboarding"]["prompts"]
                        for option in prompt["options"] if "custom_emoji" in option}
        prompts = []
        for prompt in onboarding["prompts"]:
            options = []
            for option in prompt["options"]:
                fields = {key: option[key] for key in ("id", "title", "description", "channel_ids", "role_ids")}
                replacement = replacements.pop((prompt["title"], option["title"]), None)
                options.append(fields | (self.option_emoji(replacement) if replacement else onboarding_emoji(option)))
            prompts.append(dict(prompt, options=options))
        if replacements:
            raise ValueError("Match the configured game choices in Discord Onboarding before updating their emoji.")
        desired["prompts"] = prompts
        if normalize_onboarding(onboarding) != normalize_onboarding(desired):
            self.add("Update custom game icons in Channels & Roles", "PUT", BASE + "/onboarding", desired)
        info = {"mode": "connected-emoji-update", "guild_id": GUILD,
                "icon_hash": self.s["guild"].get("icon"), "actions": self.actions}
        return dict(info, approval=digest(info))

    def media(self):
        for file in sorted((ROOT / "stickers").glob("*.png")):
            name = "Dolphin " + file.stem.removeprefix("dolphin_").replace("_", " ").title()
            if not choose(self.s["stickers"], name):
                self.add(f"Upload sticker {name}", "POST", BASE + "/stickers",
                         {"name": name, "description": f"CSUCI Clubhouse mascot: {name[8:]}", "tags": "🐬"},
                         file=str(file.relative_to(ROOT)), upload="sticker")

    def messages(self, keys=None, *, templates=None):
        templates = resources(self.cfg) if templates is None else templates
        for key in templates if keys is None else keys:
            spec = templates[key]
            title, _, graphic, links = spec
            display_cfg = self.cfg
            if key == "team-information" and (rosters := self.cfg.get("team_rosters")):
                masked, _ = roster_placeholders(rosters)
                display_cfg = dict(self.cfg, team_rosters=masked)
            cards = resource_embeds(display_cfg, key, spec)
            item = cards[0]
            file = ROOT / "graphics" / "export" / art_path(graphic) if graphic else None
            gallery = {}
            if key in TEAM_SHOWCASES:
                file = None
                for game, _, _ in ROSTER_STYLES.values():
                    path = Path("graphics/source/game-screenshots") / f"{game}.webp"
                    gallery[path.as_posix()] = hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
            elif file:
                item["image"] = {"url": f"attachment://{file.name}"}
            invite_refs = invite_references(self.cfg.get("team_invites", {}))
            ordinary = [(name, url) for name, url in links if url not in invite_refs]
            team_links = [(name, invite_refs[url]) for name, url in links if url in invite_refs]
            rows = []
            groups = (team_links, ordinary) if key == "resources" else (ordinary, team_links)
            for group in groups:
                for offset in range(0, len(group), 5):
                    rows.append({"type": 1, "components": [
                        {"type": 2, "style": 5, "label": name, "url": url}
                        for name, url in group[offset:offset + 5]
                    ]})
            body = {"embeds": cards, "allowed_mentions": ALLOWED_MENTIONS, "components": rows}
            file_hash = hashlib.sha256(file.read_bytes()).hexdigest() if file else None
            attachments = ([{"id": i, "filename": Path(path).name} for i, path in enumerate(gallery)]
                           if gallery else [{"id": 0, "filename": file.name, "description": title}] if file else [])
            signature = resource_signature(body, gallery or file_hash, self.channels)
            # The original release signed every channel ID. Keep its unchanged posts intact.
            legacy_ids = {k: v for k, v in self.channels.items() if k not in LEGACY_RESOURCE_EXCLUSIONS}
            legacy_signature = digest([body, file_hash, legacy_ids])[:18]
            item["footer"] = {"text": f"CSUCI resource · {key} · {signature}"}
            messages = self.s["messages"].get(key, [])
            if len(messages) > 1:
                raise ValueError(f"Multiple managed resource messages in #{key}.")
            route = f"/channels/{self.channels[key]}/messages"
            if messages:
                old = messages[0]
                legacy_footer = {"text": f"CSUCI resource · {key} · {legacy_signature}"}
                published_links = [(button.get("label"), button.get("url"))
                                   for row in old.get("components", []) for button in row["components"]]
                current_footer = any(e.get("footer") in (item["footer"], legacy_footer) for e in old["embeds"])
                expected_links = [(name, url) for name, url in links]
                if current_footer and (not team_links or published_links == expected_links):
                    continue
                method = "PATCH"
                route += f"/{old['id']}"
            else:
                method = "POST"
                body.update(nonce=signature, enforce_nonce=True)
            body["attachments"] = attachments
            verb = "Update" if messages else "Post"
            self.add(f"{verb} resource: {title}", method, route, body,
                     file=str(file.relative_to(ROOT)) if file else None, upload="message")
            if gallery:
                self.actions[-1].update(gallery=gallery, upload="message")

    def build_staff_structure(self):
        rows = self.s["channels"]
        by_name = {row["name"]: row for row in rows}
        specs = channel_map(self.cfg)
        matched = intro_channels(self.cfg, rows)
        for spec in self.cfg["roles"]:
            if role := choose(self.s["roles"], spec["name"]):
                self.roles[spec["key"]] = role["id"]
        for key in ("esports-staff", "community-polls", "club-photos", *STAFF_MODERATION_CHANNELS):
            if key not in matched:
                raise ValueError(f"Find the existing #{key} before moving or protecting it.")
        officers = choose(rows, "Officers and Staff", lambda row: row["type"] == 4)
        collaboration = choose(rows, "Club Collaboration", lambda row: row["type"] == 4)
        media = choose(rows, "Media Making", lambda row: row["type"] == 4)
        if not officers or not collaboration or not media:
            raise ValueError("Verify the existing staff and media categories before reorganizing them.")
        category = next(c for c in self.cfg["categories"] if c["key"] == "staff-moderation")
        self.channel(dict(category, type=4))
        moderation = self.categories["staff-moderation"]

        move_groups = ((moderation, STAFF_MODERATION_CHANNELS, "Move alert channels, moderation logs and bot management"),
                       (collaboration["id"], ("esports-staff",), "Move #esports-staff into Club Collaboration"))
        for destination, keys, label in move_groups:
            moves = [{"id": matched[key]["id"], "parent_id": destination, "lock_permissions": False}
                     for key in keys if matched[key].get("parent_id") != destination]
            if moves:
                self.add(label, "PATCH", BASE + "/channels", moves)

        # The photo channel was visible in Community and referenced in Onboarding.
        photos = matched["club-photos"]
        onboarding = self.s["onboarding"]
        onboarding_desired = onboarding_settings(onboarding)
        onboarding_desired["default_channel_ids"] = [cid for cid in onboarding["default_channel_ids"]
                                                     if cid != photos["id"]]
        defaults = onboarding_desired["default_channel_ids"]
        for prompt in onboarding_desired["prompts"]:
            for option in prompt["options"]:
                if photos["id"] in option["channel_ids"]:
                    option["channel_ids"].remove(photos["id"])
                    if not (option["channel_ids"] or option["role_ids"]):
                        option["channel_ids"] = [matched["general"]["id"]]
        if normalize_onboarding(onboarding) != normalize_onboarding(onboarding_desired):
            visible = [c for c in rows if c["id"] in defaults]
            def writable(channel):
                deny = next((int(ow["deny"]) for ow in channel.get("permission_overwrites", [])
                             if ow["id"] == GUILD and ow["type"] == 0), 0)
                return channel["type"] in (0, 5) and not (deny & bits("view", "send"))
            if len(visible) < 7 or sum(map(writable, visible)) < 5:
                raise ValueError("Review the remaining public onboarding defaults before making #club-photos private.")
            self.add("Remove the staff photo channel from new-member onboarding", "PUT", BASE + "/onboarding",
                     onboarding_desired)
        self.channel(specs["club-photos"], media["id"])
        polls = matched["community-polls"]
        staff = {self.roles[key] for key in ARCHIVE_STAFF}
        existing = polls["permission_overwrites"]
        desired = archive_overwrites(existing, staff, grant_staff=True)
        if {ow["id"]: ow for ow in desired} != {ow["id"]: ow for ow in existing}:
            self.add("Keep #community-polls private to Archive/Extra staff", "PATCH", f"/channels/{polls['id']}",
                     {"permission_overwrites": desired})

        for key, spec in specs.items():
            if spec["policy"] not in ("read", "social") or key not in matched or spec["type"] == 2:
                continue
            channel = matched[key]
            overwrites_live = channel.get("permission_overwrites", [])
            default = next((ow for ow in overwrites_live if ow["id"] == GUILD and ow["type"] == 0),
                           {"allow": "0", "deny": "0"})
            write = POST & ~P["react"]
            allow = int(default["allow"]) & ~write
            deny = (int(default["deny"]) | write) & ~P["react"]
            if (default["allow"], default["deny"]) != (str(allow), str(deny)):
                self.add(f"Allow reactions and keep publishing restricted in #{channel['name']}", "PUT",
                         f"/channels/{channel['id']}/permissions/{GUILD}",
                         {"type": 0, "allow": str(allow), "deny": str(deny)})

        retired_categories = []
        for name, approved_children in (("Community Activities", RETIRED_ACTIVITIES),
                                        ("Esports Staff", ("esports-staff",))):
            parent = choose(rows, name, lambda row: row["type"] == 4)
            if parent:
                unknown = [row for row in rows if row.get("parent_id") == parent["id"]
                           and row["name"] not in approved_children]
                if unknown:
                    raise ValueError(f"Review the remaining channels in {name} before removing that category.")
                retired_categories.append(parent)
        active_onboarding = set(defaults) | {cid for prompt in onboarding_desired["prompts"]
                                             for option in prompt["options"] for cid in option["channel_ids"]}
        for key in RETIRED_ACTIVITIES:
            if key not in by_name:
                continue
            channel = by_name[key]
            parent = by_name.get("Community Activities", {})
            if channel["type"] != 0 or channel.get("parent_id") != parent.get("id") or channel["id"] in active_onboarding:
                raise ValueError(f"Verify the location and onboarding references for #{key} before removing it.")
            history = self.s["retired"][key]
            self.add(f"Delete #{key} and {history['messages']} message(s)", "DELETE", f"/channels/{channel['id']}", None)
            self.actions[-1]["retired_history"] = history
        for parent in retired_categories:
            self.add(f"Remove empty {parent['name']} category", "DELETE", f"/channels/{parent['id']}", None)
            self.actions[-1]["empty_category"] = parent["id"]
        closing = {parent["id"] for parent in retired_categories}
        visible_order = [row["id"] for row in sorted(rows, key=lambda c: (c["position"], int(c["id"])))
                         if row["type"] == 4 and row["id"] not in closing]
        preferred_order = [cid for cid in visible_order if cid != moderation]
        preferred_order.insert(preferred_order.index(officers["id"]) + 1, moderation)
        if visible_order != preferred_order:
            self.add("Place Staff Moderation below Officers and Staff", "PATCH", BASE + "/channels",
                     [{"id": cid, "position": position} for position, cid in enumerate(preferred_order)])

        self.channels.update({key: ch["id"] for key, ch in matched.items()})
        self.restrict_jockie_administrator()
        info = {"mode": "connected-staff-structure", "guild_id": GUILD, "icon_hash": self.s["guild"].get("icon"),
                "actions": self.actions, "retired_channel_history": self.s["retired"],
                "join_safety": {"verification_level": self.s["guild"]["verification_level"],
                                "rules_screening": "MEMBER_VERIFICATION_GATE_ENABLED" in self.s["guild"]["features"],
                                "onboarding": onboarding["enabled"], "public_widget": self.s["widget"]["enabled"],
                                "enabled_automod_rules": self.s["automod_count"]}}
        return dict(info, approval=digest(info))

    def build_join_the_club(self):
        rows = self.s["channels"]
        matched = intro_channels(self.cfg, rows)
        sections = (("Start Here", JOIN_POSTS),
                    ("Competitive Esports", ("team-information", "tryouts", "esports-servers")))
        for name, keys in sections:
            parent = choose(rows, name, lambda row: row["type"] == 4)
            if not parent or any(matched.get(key, {}).get("parent_id") != parent["id"] for key in keys):
                raise ValueError(f"Verify the existing {name} channels before updating the club post.")
        if len(self.s["messages"].get("join-the-club", [])) != 1:
            raise ValueError("Verify the existing #join-the-club resource before editing it.")
        self.channels.update({key: channel["id"] for key, channel in matched.items()})
        self.messages(JOIN_POSTS)
        info = {"mode": "connected-join-the-club", "guild_id": GUILD,
                "icon_hash": self.s["guild"].get("icon"), "actions": self.actions}
        return dict(info, approval=digest(info))

    def build_competitive_rosters(self):
        matched = intro_channels(self.cfg, self.s["channels"])
        for category_name, keys in (("Start Here", ("meet-the-crew",)),
                                    ("Competitive Esports", ("team-information", "esports-servers",
                                                             "tryouts"))):
            parent = choose(self.s["channels"], category_name, lambda row: row["type"] == 4)
            if not parent or any(matched.get(key, {}).get("parent_id") != parent["id"] for key in keys):
                raise ValueError(f"Verify the existing {category_name} channels before updating the roster.")
        self.channels.update({key: channel["id"] for key, channel in matched.items()})
        self.messages(COMPETITIVE_POSTS)
        info = {"mode": "connected-competitive-rosters", "guild_id": GUILD,
                "icon_hash": self.s["guild"].get("icon"), "actions": self.actions}
        return dict(info, approval=digest(info))

    def build_media_volunteers(self):
        specs = channel_map(self.cfg)
        rows = self.s["channels"]
        roles = self.s["roles"]
        role_specs = {spec["key"]: spec for spec in self.cfg["roles"]}
        for key, spec in role_specs.items():
            if found := choose(roles, spec["name"]):
                self.roles[key] = found["id"]

        service = self.roles.get("role-picker-service")
        eligible = {key for _, _, section in panel_options(self.cfg) for _, key, _, _, _ in section}
        current = [self.roles[key] for key in sorted(eligible) if key in self.roles]
        if (service not in self.s["member_roles"] or not picker_scope_is_safe(roles, service, current)
                or eligible - self.roles.keys() - INTERESTS.keys()):
            raise ValueError("Verify the existing DOLPHIN role-picker service and its role boundary.")
        interest_ids = {self.roles[key] for key in INTERESTS if key in self.roles}
        if any(ow["id"] in interest_ids and int(ow["allow"])
               for channel in rows for ow in channel.get("permission_overwrites", [])):
            raise ValueError("Volunteer interest roles must not grant channel access or permissions.")
        for key in INTERESTS:
            if key not in self.roles:
                label = role_specs[key]["name"]
                self.add(f"Create interest role {label}", "POST", BASE + "/roles",
                         {"name": label, "permissions": "0", "hoist": False, "mentionable": False},
                         capture=f"@role:{key}")

        media = choose(rows, "Media Making", lambda row: row["type"] == 4)
        staff = choose(rows, "Officers and Staff", lambda row: row["type"] == 4)
        matched = intro_channels(self.cfg, rows)
        if (not media or not staff or any(matched.get(key, {}).get("parent_id") != media["id"]
                                         for key in ("media-assets", "media-team"))
                or PICKER_KEY not in matched):
            raise ValueError("Verify the Media Making, Officers and Staff, and role-picker channels.")
        self.channels.update({key: row["id"] for key, row in matched.items()
                              if key in ("media-assets", "media-team", "media-finished", ALERTS, PICKER_KEY)})
        asset_channel = matched["media-assets"]
        accessible = {self.roles[key] for key in PRIVATE["media"]}
        grants = asset_channel["permission_overwrites"]
        if (not any(ow["id"] == GUILD and int(ow["deny"]) & P["view"] for ow in grants)
                or any(int(ow["allow"]) & P["view"] and (ow["type"] != 0 or ow["id"] not in accessible)
                       for ow in grants)):
            raise ValueError("Confirm that #media-assets is private to the configured media roles.")

        chat = matched["media-team"]
        if chat["name"] != specs["media-team"]["name"]:
            self.add("Rename #media-team to #media-chat", "PATCH", f"/channels/{chat['id']}",
                     {"name": specs["media-team"]["name"]})
        for key, parent in (("media-finished", media), (ALERTS, staff)):
            previous = choose(rows, specs[key]["name"])
            if previous and (previous["type"] != 0 or previous.get("parent_id") != parent["id"]):
                raise ValueError(f"Review the location and type of #{key}.")
            self.channel(specs[key], parent["id"])

        library = self.cfg["media_library"]
        for item in library:
            title, caption, group = (item["title"], item["caption"], item["group"])
            filename = item["file"]
            prior = self.s["media_posts"].get(title)
            if prior:
                if (prior["description"], prior["group"], prior["attachments"]) != (
                        caption, group, [(filename, item["size"])]):
                    raise ValueError(f"Review the existing media library item {title}.")
                continue
            self.add(f"Upload {title} to #media-assets", "POST", f"/channels/{asset_channel['id']}/messages",
                     {"embeds": [{"title": title, "description": caption, "color": 0x168EFF,
                                  "footer": {"text": MEDIA_MARKER + group}}],
                      "attachments": [{"id": 0, "filename": filename, "description": title}],
                      "allowed_mentions": ALLOWED_MENTIONS, "nonce": digest(item)[:18], "enforce_nonce": True},
                     file=str((LIBRARY / filename).relative_to(ROOT)), upload="message")

        info = {"mode": "connected-media-volunteers", "guild_id": GUILD, "icon_hash": self.s["guild"].get("icon"),
                "actions": self.actions, "media_item_hashes": {item["file"]: item["sha256"] for item in library},
                "activation": "Restart DOLPHIN to post the volunteer panel with Officer interest and Suggestion DM buttons.",
                "runtime_sha256": {file: hashlib.sha256((ROOT / file).read_bytes()).hexdigest()
                                   for file in ("src/dolphin.py", "src/role_picker.py", "src/volunteers.py",
                                                "src/lfg.py", "src/model.py", "config/server.json")}}
        return dict(info, approval=digest(info))

    def build_channel_copy(self):
        rows = self.s["channels"]
        matched = intro_channels(self.cfg, rows)
        self.channels.update({key: row["id"] for key, row in matched.items()})
        start = choose(rows, "Start Here", lambda row: row["type"] == 4)
        community = choose(rows, "Community", lambda row: row["type"] == 4)
        if not start or not community:
            raise ValueError("Find Start Here and Community before updating their channels.")
        groups = ((start, ("resources", "meet-the-crew")),
                  (community, ("gaming-clips", "media-and-memes", "self-promo")))
        for category, keys in groups:
            if any(matched.get(key, {}).get("parent_id") != category["id"] for key in keys):
                raise ValueError(f"Review the existing channels in {category['name']}.")
        if set(GAME_CHAT) - matched.keys():
            raise ValueError("Please review the existing public game channels.")
        art = choose(rows, "art")
        if art and (art["type"] != 0 or art.get("parent_id") != community["id"]):
            raise ValueError("Review the existing art channel before adding one in Community.")

        specs = channel_map(self.cfg)
        self.channel(specs["art"], community["id"])
        art_id = self.channels["art"]
        promo_id = self.channels["self-promo"]
        siblings = sorted((row for row in rows if row.get("parent_id") == community["id"] and row["type"] != 2),
                          key=lambda row: (row["position"], int(row["id"])))
        existing_order = [row["id"] for row in siblings]
        desired_order = [cid for cid in existing_order if cid != art_id]
        desired_order.insert(desired_order.index(promo_id), art_id)
        if desired_order != existing_order:
            self.add("Place #art directly above #self-promo in Community", "PATCH", BASE + "/channels",
                     [{"id": cid, "position": position} for position, cid in
                      enumerate(desired_order, siblings[0]["position"])])

        for key in ("gaming-clips", "media-and-memes"):
            if matched[key].get("topic") != specs[key]["topic"]:
                self.add(f"Update the #{matched[key]['name']} topic", "PATCH", f"/channels/{self.channels[key]}",
                         {"topic": specs[key]["topic"]})

        self.messages(COPY_POSTS, templates=channel_intro_posts(self.cfg))
        info = {"mode": "connected-channel-copy", "guild_id": GUILD,
                "icon_hash": self.s["guild"].get("icon"), "actions": self.actions,
                "team_invites": sorted(invite_references(self.cfg.get("team_invites", {})).values())}
        return dict(info, approval=digest(info))

    def build_visual_polish(self):
        specs = channel_map(self.cfg)
        rows = self.s["channels"]
        matched = intro_channels(self.cfg, rows)
        self.channels.update({key: row["id"] for key, row in matched.items()})
        posts = channel_intro_posts(self.cfg)
        missing = sorted(set(POLISH_POSTS) - matched.keys())
        keys = [key for key in POLISH_POSTS if key in matched]
        for key in keys:
            references = LINK.findall(json.dumps(resource_embeds(self.cfg, key, posts[key])))
            if set(references) - self.channels.keys():
                raise ValueError(f"Some channel references in #{key} could not be verified.")
        self.messages(keys, templates=posts)

        staff = specs["staff-vc"]
        parent = choose(rows, "Officers and Staff", lambda row: row["type"] == 4)
        existing = choose(rows, staff["name"])
        if not parent or (existing and (existing["type"] != 2 or existing.get("parent_id") != parent["id"])):
            raise ValueError("Review the Officers and Staff category and any existing Staff Vc.")
        for spec in self.cfg["roles"]:
            if spec["key"] in PRIVATE[staff["policy"]]:
                live_role = choose(self.s["roles"], spec["name"])
                if not live_role:
                    raise ValueError(f"Staff Vc needs the existing {spec['name']} role.")
                self.roles[spec["key"]] = live_role["id"]
        self.channel(staff, parent["id"])

        event = matched["event-announcements"]
        announcements = choose(rows, "Announcements", lambda row: row["type"] == 4)
        if not announcements or event.get("parent_id") != announcements["id"]:
            raise ValueError("Review the existing event announcements channel before granting RSVP access.")
        dolphin = self.cfg["dolphin_id"]
        current = next((entry for entry in event["permission_overwrites"]
                        if entry["id"] == dolphin and entry["type"] == 1), {})
        allow = int(current.get("allow", 0)) | RSVP_ACCESS
        deny = int(current.get("deny", 0)) & ~RSVP_ACCESS
        if (current.get("allow"), current.get("deny")) != (str(allow), str(deny)):
            self.add("Allow DOLPHIN alone to post and seed RSVP reactions in #event-announcements",
                     "PUT", f"/channels/{event['id']}/permissions/{dolphin}",
                     {"type": 1, "allow": str(allow), "deny": str(deny)})
        info = {"mode": "connected-visual-polish", "guild_id": GUILD, "icon_hash": self.s["guild"].get("icon"),
                "actions": self.actions, "missing_public_channels": missing,
                "activation": "After approval, restart the existing DOLPHIN runtime and sync the staging /rsvp command.",
                "runtime_sha256": {file: hashlib.sha256((ROOT / file).read_bytes()).hexdigest()
                                   for file in ("src/dolphin.py", "src/rsvp.py", "src/lfg.py")}}
        return dict(info, approval=digest(info))

    def build_channel_intros(self):
        specs = channel_map(self.cfg)
        matched = intro_channels(self.cfg, self.s["channels"])
        self.channels.update({key: channel["id"] for key, channel in matched.items()})
        posts = channel_intro_posts(self.cfg)
        applicable = [key for key in posts if key in self.channels and
                      all(link in self.channels for link in LINK.findall(posts[key][1]))]
        self.messages(applicable, templates=posts)
        skipped_forums = []
        for key, threads in self.s.get("forums", {}).items():
            forum = matched[key]
            spec = specs[key]
            name = forum_guide_name(spec)
            existing = [thread for thread in threads if thread["name"] == name and thread["owner_id"] == BUILDER]
            if len(existing) > 1:
                raise ValueError(f"Review duplicate guides in #{spec['name']}.")
            if not existing and forum.get("flags", 0) & (1 << 4):
                continue
            file = f"graphics/export/channel-intros/{key}.png"
            title = name.split(" · ", 1)[1]
            art_hash = hashlib.sha256((ROOT / file).read_bytes()).hexdigest()[:18]
            footer = {"text": f"CSUCI guide art · {key} · {art_hash}"}
            message = {"embeds": [{"title": title, "description": spec["topic"], "color": 0x168EFF,
                                    "image": {"url": f"attachment://{key}.png"}, "footer": footer}],
                       "allowed_mentions": ALLOWED_MENTIONS,
                       "attachments": [{"id": 0, "filename": f"{key}.png", "description": f"{title} channel card"}]}
            if existing:
                thread = existing[0]
                if any(item.get("footer") == footer for item in thread["starter_embeds"]):
                    continue
                if thread["thread_metadata"]["archived"]:
                    skipped_forums.append(key)
                    continue
                route = f"/channels/{thread['id']}"
                self.add(f"Refresh the intro guide in #{spec['name']}", "PATCH", f"{route}/messages/{thread['id']}",
                         message, file=file, upload="message")
            else:
                self.add(f"Post the intro guide in #{spec['name']}", "POST", f"/channels/{forum['id']}/threads",
                         {"name": name, "message": message, "auto_archive_duration": 1440},
                         file=file, upload="message")
        info = {"mode": "connected-channel-intros", "guild_id": GUILD,
                "icon_hash": self.s["guild"].get("icon"), "actions": self.actions,
                "skipped_channels": sorted(set(posts) - set(applicable)), "archived_guides": sorted(skipped_forums)}
        return dict(info, approval=digest(info))

    def build_community_update(self):
        rows = self.s["channels"]
        guild = self.s["guild"]
        specs = channel_map(self.cfg)
        for spec in self.cfg["roles"]:
            if row := choose(self.s["roles"], spec["name"]):
                self.roles[spec["key"]] = row["id"]
        landing, chat = welcome_pair(guild, rows)
        categories = {cat["key"]: cat for cat in self.cfg["categories"]}
        team_keys = ("overwatch-team", "valorant-team", "marvel-rivals-team")
        for key in ("start-here", "community", "play-together", *team_keys):
            category = find_channel(rows, dict(categories[key], type=4))
            if not category:
                raise ValueError(f"Find the existing {categories[key]['name']} category before applying the update.")
            self.categories[key] = category["id"]
        if landing["name"] == "general" and chat["name"] == "welcome":
            self.add("Prepare the original welcome channel for the swap", "PATCH", f"/channels/{chat['id']}",
                     {"name": WELCOME_SWAP})
        for key, source, parent in (("welcome", landing, "start-here"), ("general", chat, "community")):
            self.channels[key] = source["id"]
            desired = {"name": key, "parent_id": self.categories[parent], "topic": specs[key]["topic"],
                       "permission_overwrites": overwrites("talk", self.roles, 0)}
            changes = patch_fields(source, desired)
            if key == "welcome":
                siblings = [(row["position"], int(row["id"])) for row in rows
                            if row.get("parent_id") == self.categories[parent]
                            and row["id"] not in (landing["id"], chat["id"]) and row["type"] == 0]
                if siblings and ("parent_id" in changes or (source["position"], int(source["id"])) > min(siblings)):
                    changes["position"] = max(0, min(siblings)[0] - 1)
            if changes:
                self.add(f"Set #{key} in {categories[parent]['name']}", "PATCH", f"/channels/{source['id']}", changes)
        flags = guild.get("system_channel_flags", 0)
        if flags & SUPPRESS_JOIN_NOTICES:
            self.add("Turn on join notices and their sticker reply button", "PATCH", BASE,
                     {"system_channel_flags": flags & ~SUPPRESS_JOIN_NOTICES})
        for key in ("rules", "introductions", PICKER_KEY, "music-requests"):
            channel = find_channel(rows, specs[key])
            if key == PICKER_KEY and not channel:
                continue
            if not channel:
                raise ValueError(f"Find the existing #{key} before applying the update.")
            self.channels[key] = channel["id"]
            if key == "music-requests" and channel.get("topic") != specs[key]["topic"]:
                self.add(f"Update the #{key} topic", "PATCH", f"/channels/{channel['id']}", {"topic": specs[key]["topic"]})
        voice = ([(spec["key"], key) for key in team_keys for spec in categories[key]["channels"] if spec["type"] == 2]
                 + [("music-voice", "play-together")])
        for key, category in voice:
            self.channel(specs[key], self.categories[category])
        jockie = self.s.get("music_bot_installed", False)
        if jockie:
            planned = set(self.channels[key] for key, _ in voice)
            for row in rows:
                if row["id"] in planned or not (row["type"] == 2 or row["id"] == self.channels["music-requests"]):
                    continue
                key = "music-requests" if row["id"] == self.channels["music-requests"] else "other-voice"
                access = jockie_member_overwrite(key, row["type"])
                if access not in row.get("permission_overwrites", []):
                    self.add(f"Set Jockie Music access in {row['name']}", "PUT",
                             f"/channels/{row['id']}/permissions/{JOCKIE_MUSIC}",
                             {field: value for field, value in access.items() if field != "id"})
        posts = channel_intro_posts(self.cfg)
        if PICKER_KEY not in self.channels:
            title, body, art, buttons = posts["welcome"]
            body = body.replace("in [[pick-your-roles]]", "in **Channels & Roles**")
            posts["welcome"] = (title, body, art, buttons)
        self.messages(["welcome", "general", "music-requests", *(key for key, _ in voice)], templates=posts)
        info = {"mode": "connected-community-update", "guild_id": GUILD, "icon_hash": guild.get("icon"),
                "actions": self.actions, "music_bot_installed": jockie,
                "activation": "DOLPHIN will restart and remove /lfg, /duo, and /kudos from this server."}
        return dict(info, approval=digest(info))

    def build_role_picker(self):
        rows, live_roles = self.s["channels"], self.s["roles"]
        specs = channel_map(self.cfg)
        picker_roles = {key for _, _, options in panel_options(self.cfg) for _, key, _, _, _ in options}
        service = choose(live_roles, PICKER_ROLE, lambda row: not row.get("managed"))
        service_ref = service["id"] if service else "@role:role-picker-service"
        for role in self.cfg["roles"]:
            if role["key"] == "role-picker-service":
                continue
            found = choose(live_roles, role["name"], lambda row: not row.get("managed"))
            if found:
                self.roles[role["key"]] = found["id"]
        rank_keys = {self.roles[key] for key in picker_roles}
        eligible = [row["id"] for row in sorted(live_roles, key=role_rank) if row["id"] in rank_keys]
        if any(int(role["permissions"]) for role in live_roles if role["id"] in rank_keys):
            raise ValueError("A role-picker choice has guild permissions. Review its configuration.")
        if not service:
            self.add("Create the DOLPHIN role picker service role", "POST", BASE + "/roles",
                     {"name": PICKER_ROLE, "permissions": "0", "hoist": False, "mentionable": False}, capture=service_ref)
        if not picker_scope_is_safe(live_roles, service_ref, eligible):
            self.add("Place the opt-in roles below DOLPHIN’s service role", "PATCH", BASE + "/roles",
                     picker_role_positions(live_roles, service_ref, eligible))
        guard = {"service": service_ref, "eligible": eligible}
        if not service or int(service["permissions"]) != P["roles"]:
            self.add("Allow the DOLPHIN service role to manage roles below it", "PATCH", BASE + f"/roles/{service_ref}",
                     {"permissions": str(P["roles"])})
            self.actions[-1]["role_scope"] = guard
        if service_ref not in self.s["member_roles"]:
            self.add("Assign the service role to DOLPHIN", "PUT", BASE + f"/members/{self.cfg['dolphin_id']}/roles/{service_ref}", None)
            self.actions[-1]["role_scope"] = guard

        start = choose(rows, "Start Here", lambda row: row["type"] == 4)
        if not start:
            raise ValueError("Find the Start Here category before deploying the role picker.")
        self.channels.update({key: row["id"] for key, row in intro_channels(self.cfg, rows).items()})
        self.channel(specs[PICKER_KEY], start["id"])
        picker_id, welcome = self.channels[PICKER_KEY], self.channels["welcome"]
        siblings = sorted((row for row in rows if row.get("parent_id") == start["id"] and row["type"] == 0),
                          key=lambda row: (row["position"], int(row["id"])))
        order = [row["id"] for row in siblings if row["id"] != picker_id]
        order.insert(order.index(welcome) + 1, picker_id)
        if order != [row["id"] for row in siblings]:
            self.add("Place #pick-your-roles right below #welcome", "PATCH", BASE + "/channels",
                     [{"id": cid, "position": index + siblings[0]["position"]} for index, cid in enumerate(order)])

        old = self.s.get("retiring_channel")
        old_id = old["id"] if old else None
        active = self.s["onboarding"]
        desired = onboarding_settings(active)
        desired["default_channel_ids"] = list(dict.fromkeys(
            [picker_id if cid == old_id else cid for cid in desired["default_channel_ids"]] + [picker_id]))
        retired_role = choose(live_roles, "Looking for Group", lambda row: not row.get("managed"))
        for prompt in desired["prompts"]:
            if prompt["title"] == "What updates would you like?":
                prompt["options"] = [opt for opt in prompt["options"] if opt["title"].casefold() != "looking for group"]
            for opt in prompt["options"]:
                if old_id in opt["channel_ids"]:
                    opt["channel_ids"].remove(old_id)
                    if not (opt["channel_ids"] or opt["role_ids"]):
                        opt["channel_ids"] = [self.channels["general"]]
        if normalize_onboarding(active) != normalize_onboarding(desired):
            self.add("Show the role picker in Onboarding and clear Looking for Group links", "PUT", BASE + "/onboarding", desired)
        self.messages(["welcome", "faq", PICKER_KEY], templates=channel_intro_posts(self.cfg))
        if old:
            self.add(f"Delete #looking-for-group ({old['posts']} recent posts, {old['member_posts']} by members)",
                     "DELETE", f"/channels/{old_id}", None)
        if retired_role:
            self.add("Remove the retired Looking for Group notification role", "DELETE", BASE + f"/roles/{retired_role['id']}", None)
        info = {"mode": "connected-role-picker", "guild_id": GUILD, "icon_hash": self.s["guild"].get("icon"),
                "actions": self.actions, "retiring_channel": old,
                "activation": "Restart DOLPHIN to publish and seed the game and alert reaction panels."}
        return dict(info, approval=digest(info))

    def restrict_jockie_administrator(self):
        for role in self.s["roles"]:
            if role["id"] not in self.s["jockie_roles"] or (role.get("tags") or {}).get("bot_id") != JOCKIE_MUSIC:
                continue
            permissions = int(role["permissions"])
            if permissions & P["admin"]:
                highest = self.s.get("builder_role_rank")
                if highest is not None and highest <= role_rank(role):
                    raise ValueError("The staging builder must be above Jockie Music to remove Administrator.")
                for key in ("music-voice", "music-requests"):
                    cid = self.channels[key]
                    row = next(channel for channel in self.s["channels"] if channel["id"] == cid)
                    access = jockie_member_overwrite(key, row["type"])
                    if access not in row["permission_overwrites"]:
                        self.add(f"Keep Jockie Music working in {row['name']}", "PUT",
                                 f"/channels/{cid}/permissions/{JOCKIE_MUSIC}",
                                 {field: value for field, value in access.items() if field != "id"})
                self.add("Remove Jockie Music’s Administrator access to private channels", "PATCH", BASE + f"/roles/{role['id']}",
                         {"permissions": str(permissions & ~P["admin"])})

    def build_moderation_update(self):
        rows, live_roles = self.s["channels"], self.s["roles"]
        specs = channel_map(self.cfg)
        for key in ("rules", "report-a-problem", "moderation-alerts", "event-announcements", "music-requests", "music-voice"):
            channel = find_channel(rows, specs[key])
            if channel is not None:
                self.channels[key] = channel["id"]
        role_specs = {role["key"]: role for role in self.cfg["roles"]}
        staff = {choose(live_roles, role_specs[key]["name"], lambda row: not row.get("managed"))["id"]
                 for key in ARCHIVE_STAFF}
        moderator = choose(live_roles, role_specs["moderator"]["name"], lambda row: not row.get("managed"))
        permissions = int(moderator["permissions"])
        if not permissions & P["ban"]:
            self.add("Give Moderators the native Ban Members permission", "PATCH", BASE + f"/roles/{moderator['id']}",
                     {"permissions": str(permissions | P["ban"])})
        self.automod(giveaways_only=True)
        self.messages(["rules"])

        archive_names = {"archive", "extra", "archive/extra", "archive / extra"}
        archives = {row["id"] for row in rows if row["type"] == 4 and row["name"].strip().casefold() in archive_names}
        if not archives:
            raise ValueError("Find the Archive/Extra category before updating staff access.")
        archive_children = {spec["name"] for spec in specs.values() if spec["policy"] == "archive"}
        for row in sorted(rows, key=lambda c: (c["type"] != 4, c["position"], c["id"])):
            if row["id"] not in archives and row.get("parent_id") not in archives:
                continue
            existing = row["permission_overwrites"]
            hidden = any(ow["id"] == GUILD and int(ow["deny"]) & P["view"] for ow in existing)
            grant_staff = row["id"] in archives or row["name"] in archive_children or not hidden
            desired = archive_overwrites(existing, staff, grant_staff=grant_staff)
            if {ow["id"]: ow for ow in desired} != {ow["id"]: ow for ow in existing}:
                self.add(f"Restrict {row['name']} to staff and moderators", "PATCH", f"/channels/{row['id']}",
                         {"permission_overwrites": desired})

        self.restrict_jockie_administrator()
        info = {"mode": "connected-moderation-update", "guild_id": GUILD,
                "icon_hash": self.s["guild"].get("icon"), "actions": self.actions}
        return dict(info, approval=digest(info))

    def build(self, *, live, icon=False):
        self.roles_plan()
        self.plan_emojis()
        for name, _ in GAME_MARKS.values():
            emoji_id = self.emojis.get(name, {}).get("emoji_id", "")
            if emoji_id.startswith("@emoji:"):
                self.cfg["welcome_game_emojis"][name] = f"<:{name}:{emoji_id}>"
        for cat in self.cfg["categories"]:
            self.channel(dict(cat, type=4))
            for ch in cat["channels"]:
                if ch["type"] not in (5, 15):
                    self.channel(ch, self.categories[cat["key"]])
        self.guild_plan()
        for cat in self.cfg["categories"]:
            for ch in cat["channels"]:
                if ch["type"] in (5, 15):
                    self.channel(ch, self.categories[cat["key"]])
        self.positions()
        self.automod()
        self.media()
        self.messages()
        self.onboarding()
        if icon and not self.s["guild"].get("icon"):
            self.add("Set the supplied, byte-identical logo on an empty icon slot", "PATCH", BASE, {},
                     file=LOGO, upload="icon")
        info = {"mode": "connected-read-only" if live else "offline-rehearsal",
                "guild_id": GUILD, "icon_hash": self.s["guild"].get("icon"), "manual": MANUAL,
                "unmanaged_channels": sorted(c["name"] for c in self.s["channels"] if
                                             c["id"] not in {*self.channels.values(),
                                                              *self.categories.values()}),
                "actions": self.actions}
        return dict(info, approval=digest(info))


def onboarding_emoji(option):
    emoji = option.get("emoji") or {}
    return {"emoji_id": option.get("emoji_id", emoji.get("id")),
            "emoji_name": option.get("emoji_name", emoji.get("name")),
            "emoji_animated": bool(option.get("emoji_animated", emoji.get("animated")))}


def onboarding_settings(onboarding):
    settings = {key: onboarding[key] for key in ("enabled", "mode", "default_channel_ids")}
    settings["prompts"] = [dict(prompt, options=[
        {key: option[key] for key in ("id", "title", "description", "channel_ids", "role_ids")} | onboarding_emoji(option)
        for option in prompt["options"]]) for prompt in onboarding["prompts"]]
    return settings


def normalize_onboarding(obj):
    prompts = []
    for p in obj.get("prompts", []):
        options = []
        for o in p["options"]:
            fields = {k: o[k] for k in ("id", "title", "description")}
            fields.update(onboarding_emoji(o), channel_ids=sorted(o["channel_ids"]), role_ids=sorted(o["role_ids"]))
            options.append(fields)
        prompts.append({k: p[k] for k in ("id", "title", "type", "single_select", "required",
                                          "in_onboarding")} | {"options": options})
    return obj.get("enabled"), obj.get("mode", 0), sorted(obj.get("default_channel_ids", [])), prompts


POINTER = re.compile(r"@(?:role|category|channel|emoji):[a-z0-9_-]+")
LINK = re.compile(r"\[\[([a-z0-9-]+)\]\]")
ROSTER_SLOT = re.compile(r"@roster:[a-z0-9-]+:(?:main|substitutes):\d+:[a-f0-9]{16}")


def resource_signature(body, file_hash, channels):
    linked = set(LINK.findall(json.dumps(body["embeds"])))
    return digest([body, file_hash, {key: channels[key] for key in linked}])[:18]


def substitute(value, ids, channels):
    if isinstance(value, dict):
        return {k: substitute(v, ids, channels) for k, v in value.items()}
    if isinstance(value, list):
        return [substitute(v, ids, channels) for v in value]
    if isinstance(value, str):
        value = POINTER.sub(lambda m: ids[m.group(0)], value)
        return LINK.sub(lambda m: "<#" + ids.get(channels[m[1]], channels[m[1]]) + ">", value)
    return value


def execute(plan, planner, rest, *, deferred_colors=None):
    ids = {}
    private_urls = {ref: url for url, ref in invite_references(planner.cfg.get("team_invites", {})).items()}
    _, roster_names = roster_placeholders(planner.cfg["team_rosters"]) if "team_rosters" in planner.cfg else ({}, {})
    for idx, action in enumerate(plan["actions"], 1):
        route = substitute(action["route"], ids, planner.channels)
        body = substitute(action["body"], ids, planner.channels)
        file = ROOT / action["file"] if "file" in action else None
        upload = action.get("upload")
        if file and hashlib.sha256(file.read_bytes()).hexdigest() != action["sha256"]:
            raise ValueError("An asset changed after the live dry run.")
        if gallery := action.get("gallery"):
            file = [ROOT / path for path in gallery]
            if any(hashlib.sha256(path.read_bytes()).hexdigest() != expected
                   for path, expected in zip(file, gallery.values())):
                raise ValueError("Game artwork changed after the live dry run.")
        if scope := action.get("role_scope"):
            service = substitute(scope["service"], ids, planner.channels)
            eligible = substitute(scope["eligible"], ids, planner.channels)
            if not picker_scope_is_safe(rest.request("GET", BASE + "/roles"), service, eligible):
                raise ValueError("Discord role order did not restrict the picker to its opt-in roles.")
        if upload in ("emoji", "icon"):
            field, mime = ("image", EMOJI_TYPES[file.suffix]) if upload == "emoji" else ("icon", "jpeg")
            body[field] = f"data:image/{mime};base64," + base64.b64encode(file.read_bytes()).decode()
            file = None
        # Hash rendered resources against resolved channel IDs so an immediate rerun is clean.
        if "/messages" in route and body["embeds"][0]["footer"]["text"].startswith("CSUCI resource · "):
            item = body["embeds"][0]
            old = item["footer"]["text"]
            template = dict(action["body"])
            template.pop("nonce", None)
            template.pop("enforce_nonce", None)
            template.pop("attachments", None)
            template["embeds"] = [dict(embed) for embed in template["embeds"]]
            template["embeds"][0].pop("footer", None)
            for card in template["embeds"]:
                if "description" in card:
                    card["description"] = POINTER.sub(lambda m: ids[m.group(0)], card["description"])
            rendered_ids = {k: ids.get(v, v) for k, v in planner.channels.items()}
            signature = resource_signature(template, action.get("gallery") or action.get("sha256"), rendered_ids)
            item["footer"]["text"] = old.rsplit(" · ", 1)[0] + " · " + signature
            if "nonce" in body:
                body["nonce"] = signature
        if upload == "message":
            first_card = next(iter(body.get("embeds", [])), {})
            if first_card.get("footer", {}).get("text", "").startswith("CSUCI resource · team-information · "):
                for card in body["embeds"][1:]:
                    for field in card.get("fields", []):
                        field["value"] = ROSTER_SLOT.sub(lambda match: roster_names[match[0]], field["value"])
            for row in body.get("components", []):
                for button in row["components"]:
                    if button.get("url", "").startswith("@team-invite:"):
                        button["url"] = private_urls[button["url"]]
        if retired := action.get("retired_history"):
            current = rest.request("GET", route + "/messages?limit=100")
            if (len(current), current[0]["id"] if current else None) != (retired["messages"], retired["latest"]):
                raise ValueError("A retiring channel changed after the dry run. Review before deleting.")
        if empty := action.get("empty_category"):
            if any(row.get("parent_id") == empty for row in rest.request("GET", BASE + "/channels")):
                raise ValueError("A retiring category still has a channel. Review before deleting.")
        log("write-start", step=idx, label=action["label"])
        try:
            result = rest.request(action["method"], route, body, file=file, sticker=upload == "sticker",
                                  nonce_safe="enforce_nonce" in body if isinstance(body, dict) else False)
        except APIError as error:
            color_only = route.startswith(BASE + "/roles/") and action["method"] == "PATCH" and set(body) == {"colors"}
            if deferred_colors is None or not color_only or error.status != 403 or error.code != 50013:
                raise
            deferred_colors.append(action)
            log("write-deferred", step=idx, label=action["label"])
            print(f"{idx:3}/{len(plan['actions'])}  Deferred: {action['label']} (Discord role hierarchy)")
            continue
        if "capture" in action:
            if not SNOWFLAKE.fullmatch(str(result["id"])):
                raise ValueError("Discord returned an invalid ID.")
            ids[action["capture"]] = result["id"]
        log("write-done", step=idx, label=action["label"])
        print(f"{idx:3}/{len(plan['actions'])}  {action['label']}")
    return {k: ids.get(v, v) for k, v in planner.channels.items()}


@contextmanager
def build_lock():
    import msvcrt
    path = ROOT / ".local/build.lock"
    path.parent.mkdir(exist_ok=True)
    with path.open("a+b") as lock:
        if not path.stat().st_size:
            lock.write(b"0")
            lock.flush()
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError:
            raise ValueError("A second builder process is already applying a plan.") from None
        try:
            yield
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)


def main():
    parser = argparse.ArgumentParser(description="CSUCI staging-only server builder")
    parser.add_argument("mode", choices=["offline", "preview", "apply", "verify"])
    parser.add_argument("--approval", help="Paste the approval code from the reviewed live preview.")
    scope = parser.add_mutually_exclusive_group()
    scope.add_argument("--staff-structure", action="store_true",
                       help="Review staff categories, private channels, and the retirement of two activity channels.")
    scope.add_argument("--join-the-club", action="store_true",
                       help="Review the existing Join the Club post with its team links.")
    scope.add_argument("--competitive-rosters", action="store_true",
                       help="Review the team resources, rosters, server directory, officer links and bulletin board.")
    scope.add_argument("--media-volunteers", action="store_true",
                       help="Review media uploads, Media Making changes, and the volunteer picker.")
    scope.add_argument("--channel-copy", action="store_true",
                       help="Refresh public channel copy and team links and add #art in Community.")
    scope.add_argument("--visual-polish", action="store_true",
                       help="Review Start Here, public game cards, Staff Vc, and RSVP bot access.")
    scope.add_argument("--emojis-only", action="store_true",
                       help="Only upload the supplied emojis and update the game picker icons.")
    scope.add_argument("--support-only", action="store_true",
                       help="Only update support, media and archive channels.")
    scope.add_argument("--presentation-only", action="store_true",
                       help="Only update the game graphics, selected role colors, and staff channels.")
    scope.add_argument("--channel-intros-only", action="store_true",
                       help="Add or update introductions in existing text and voice chat channels.")
    scope.add_argument("--community-only", action="store_true",
                       help="Update the welcome swap, paired team voice rooms, and music setup.")
    scope.add_argument("--role-picker-only", action="store_true",
                       help="Deploy the Start Here role picker and retire the Looking for Group channel.")
    scope.add_argument("--moderation-only", action="store_true",
                       help="Refresh rules, giveaway filters, Moderator bans, and Archive/Extra privacy.")
    parser.add_argument("--set-icon-if-empty", action="store_true",
                        help="Include the supplied icon only when the staging icon slot is empty.")
    args = parser.parse_args()
    cfg = load_config()
    scoped = any((args.emojis_only, args.support_only, args.presentation_only, args.channel_intros_only,
                  args.community_only, args.role_picker_only, args.moderation_only, args.visual_polish, args.channel_copy,
                  args.media_volunteers, args.competitive_rosters, args.join_the_club, args.staff_structure))
    if scoped and (args.mode == "offline" or args.set_icon_if_empty):
        parser.error("Use a scoped update with preview, apply, or verify.")
    if args.mode == "offline":
        plan = Planner(cfg, empty_snapshot()).build(live=False, icon=args.set_icon_if_empty)
        save_json(BLUEPRINT, plan)
        print(f"{len(plan['actions'])} simulated actions. Full preview: {BLUEPRINT}")
        return
    if not scoped or args.presentation_only or args.channel_intros_only or args.competitive_rosters:
        cfg["team_invites"] = load_team_invites()
        cfg["team_rosters"] = load_team_rosters()
    elif args.channel_copy or args.visual_polish or args.join_the_club:
        cfg["team_invites"] = load_team_invites()
    if args.media_volunteers:
        cfg["media_library"] = load_library()
    dolphin_setup = ROOT / ".local/dolphin.json"
    if (not scoped or args.support_only or args.role_picker_only or args.visual_polish or args.media_volunteers) and dolphin_setup.exists():
        dolphin = read_json(dolphin_setup)["application_id"]
        if dolphin == BUILDER or not SNOWFLAKE.fullmatch(dolphin):
            raise ValueError("Check the saved DOLPHIN application ID before applying channel permissions.")
        cfg["dolphin_id"] = dolphin
    if (args.support_only or args.role_picker_only or args.visual_polish or args.media_volunteers) and "dolphin_id" not in cfg:
        raise ValueError("Connect DOLPHIN before deploying its channel.")
    token = load_token("builder")
    reader = Rest(token)
    live_file, read_snapshot = LIVE, inspect
    if args.staff_structure:
        live_file, read_snapshot = STAFF_STRUCTURE_LIVE, inspect_staff_structure
    elif args.join_the_club:
        live_file, read_snapshot = JOIN_LIVE, partial(inspect_resource_update, keys=JOIN_POSTS)
    elif args.competitive_rosters:
        live_file, read_snapshot = COMPETITIVE_LIVE, partial(inspect_resource_update, keys=COMPETITIVE_POSTS)
    elif args.media_volunteers:
        live_file, read_snapshot = MEDIA_VOLUNTEERS_LIVE, inspect_media_volunteers
    elif args.channel_copy:
        live_file, read_snapshot = COPY_LIVE, inspect_channel_copy
    elif args.visual_polish:
        live_file, read_snapshot = POLISH_LIVE, inspect_visual_polish
    elif args.support_only:
        live_file, read_snapshot = SUPPORT_LIVE, inspect_support
    elif args.emojis_only:
        live_file, read_snapshot = EMOJI_LIVE, inspect_emojis
    elif args.presentation_only:
        live_file, read_snapshot = PRESENTATION_LIVE, inspect_presentation
    elif args.channel_intros_only:
        live_file, read_snapshot = CHANNEL_INTROS_LIVE, inspect_channel_intros
    elif args.community_only:
        live_file, read_snapshot = COMMUNITY_LIVE, inspect_community
    elif args.role_picker_only:
        live_file, read_snapshot = ROLE_PICKER_LIVE, inspect_role_picker
    elif args.moderation_only:
        live_file, read_snapshot = MODERATION_LIVE, inspect_moderation

    def make_plan(planner):
        if args.staff_structure:
            return planner.build_staff_structure()
        if args.join_the_club:
            return planner.build_join_the_club()
        if args.competitive_rosters:
            return planner.build_competitive_rosters()
        if args.media_volunteers:
            return planner.build_media_volunteers()
        if args.channel_copy:
            return planner.build_channel_copy()
        if args.visual_polish:
            return planner.build_visual_polish()
        if args.moderation_only:
            return planner.build_moderation_update()
        if args.role_picker_only:
            return planner.build_role_picker()
        if args.community_only:
            return planner.build_community_update()
        if args.channel_intros_only:
            return planner.build_channel_intros()
        if args.presentation_only:
            return planner.build_presentation_update()
        if args.support_only:
            return planner.build_support_update()
        if args.emojis_only:
            return planner.build_emoji_update()
        return planner.build(live=True, icon=args.set_icon_if_empty)

    def verify_live(prior_icon=None, deferred_colors=()):
        if not scoped:
            verify(reader, cfg, prior_icon, enforce_icon=(args.mode == "apply" and not args.set_icon_if_empty))
            return
        snapshot = read_snapshot(reader, cfg)
        verified_planner = Planner(cfg, snapshot)
        remaining = make_plan(verified_planner)["actions"]
        if remaining != list(deferred_colors) or (prior_icon and snapshot["guild"].get("icon") != prior_icon):
            raise ValueError("Discord verification found remaining changes or a changed server icon.")
        if (args.community_only or args.role_picker_only or args.media_volunteers or args.staff_structure) and args.mode == "apply":
            verification_file = ROOT / ".local/verification.json"
            if verification_file.is_file():
                previous = read_json(verification_file)
                if previous.get("verified"):
                    previous["channels"].update(verified_planner.channels)
                    if args.role_picker_only:
                        previous["channels"].pop("looking-for-group", None)
                        previous["roles"].pop("looking-for-group", None)
                        previous["roles"].update(verified_planner.roles)
                    if args.media_volunteers:
                        previous["roles"].update(verified_planner.roles)
                    if args.staff_structure:
                        for key in RETIRED_ACTIVITIES:
                            previous["channels"].pop(key, None)
                    save_json(verification_file, previous)
        if deferred_colors:
            print(f"Discord verified all applied changes. {len(deferred_colors)} role color update(s) remain.")
        else:
            print("Discord verified all changes in the approved update.")

    if args.mode == "apply":
        with build_lock():
            old = read_json(live_file)
            snapshot = read_snapshot(reader, cfg)
            planner = Planner(cfg, snapshot)
            plan = make_plan(planner)
            if not args.approval or args.approval != old["approval"] or plan != old:
                raise ValueError("The approval is missing or the live plan changed. Run and review a new preview.")
            backup = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + ".json"
            for messages in snapshot.get("messages", {}).values():
                for message in messages:
                    message.pop("components", None)
            for message in snapshot.get("messages", {}).get("team-information", []):
                for item in message["embeds"]:
                    item.pop("fields", None)
            save_json(ROOT / "backups" / backup, snapshot)
            deferred_colors = [] if args.presentation_only else None
            execute(plan, planner, Rest(token, writable=True), deferred_colors=deferred_colors)
            verify_live(snapshot["guild"].get("icon"), deferred_colors or ())
        return
    if args.mode == "verify":
        verify_live()
        return
    snapshot = read_snapshot(reader, cfg)
    plan = make_plan(Planner(cfg, snapshot))
    save_json(live_file, plan)
    for action in plan["actions"]:
        print(action["label"])
    if plan.get("activation"):
        print(plan["activation"])
    if args.community_only:
        print("Jockie Music is installed." if plan["music_bot_installed"] else "Jockie Music still needs Discord authorization.")
    for role in plan.get("blocked_role_colors", []):
        print(f"Role color needs the server owner: {role}")
    print(f"{len(plan['actions'])} proposed writes. Full preview: {live_file}")
    print(f"Approval code: {plan['approval']}")


def verify(rest, cfg, prior_icon=None, *, enforce_icon=False):
    current = inspect(rest, cfg)
    planner = Planner(cfg, current)
    remaining = planner.build(live=True)
    icon = current["guild"].get("icon")
    icon_ok = bool(icon) and (not enforce_icon or prior_icon == icon)
    save_json(ROOT / ".local/verification.json", {"verified": not remaining["actions"] and icon_ok,
                                                 "remaining": remaining["actions"], "icon_ok": icon_ok,
                                                 "manual": MANUAL, "channels": planner.channels, "roles": planner.roles})
    if remaining["actions"] or not icon_ok:
        raise ValueError("Live verification found drift or a missing icon. See .local/verification.json.")
    print("API verification passed. Complete the manual acceptance checklist before launch.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, RuntimeError, KeyError, OSError) as error:
        hint = str(error) if isinstance(error, (ValueError, RuntimeError)) else type(error).__name__
        print("Build stopped: " + hint, file=sys.stderr)
        raise SystemExit(1) from None
