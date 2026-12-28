"""Canonical server model, shared by the builder, bot, preview and tests."""

import hashlib
import json
from pathlib import Path
import re
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
GUILD = "1582189447003246694"
BUILDER = "1582190403208216689"
API = "https://discord.com/api/v10"
LOGO = "csuci-esports-logo.jpg"
EMOJI_TYPES = {".png": "png", ".gif": "gif"}


def emoji_assets():
    files = sorted(path for path in (ROOT / "emojis").iterdir() if path.suffix in EMOJI_TYPES)
    if len({path.stem for path in files}) != len(files):
        raise ValueError("Give each server emoji a unique name.")
    return {path.stem: path for path in files}

P = {name: 1 << bit for name, bit in {
    "invite": 0, "ban": 2, "admin": 3, "channels": 4, "guild": 5, "react": 6, "audit": 7,
    "view": 10, "send": 11, "manage_messages": 13, "embed": 14, "attach": 15,
    "history": 16, "mass_mention": 17, "external_emoji": 18, "connect": 20, "speak": 21,
    "move": 24, "roles": 28, "webhooks": 29, "commands": 31, "events": 33,
    "threads_manage": 34, "threads_create": 35, "threads_private": 36,
    "threads_send": 38, "activities": 39, "timeout": 40, "create_events": 44, "polls": 49,
}.items()}


def bits(*names):
    return sum(P[name] for name in set(names))


EVERYONE = bits("view", "send", "react", "embed", "attach", "history", "connect",
                "speak", "commands", "threads_send")
ROLE_BITS = {
    "moderator": bits("ban", "manage_messages", "threads_manage", "timeout", "audit"),
    "event-coordinator": bits("create_events", "events"),
    "role-picker-service": bits("roles"),
}
POST = bits("send", "threads_send", "threads_create", "threads_private", "polls", "react")
EXEC = {"president", "vice-president", "treasurer", "secretary", "club-advisor"}
PUBLISHERS = EXEC | {"officer", "moderator", "event-coordinator",
                    "esports-lounge-director", "social-media-marketing-lead"}
TICKET_STAFF = EXEC | {"officer", "moderator", "esports-staff"}
ARCHIVE_STAFF = TICKET_STAFF | {"esports-lounge-director"}
TICKET_BOT = bits("view", "send", "history", "threads_private", "threads_send", "threads_manage")
VOLUNTEER_BOT = bits("view", "send", "history", "embed")
PICKER_BOT = bits("view", "send", "history", "embed", "react")
ESPORTS_STAFF = TICKET_STAFF | {"esports-lounge-director", "team-captain"}
PRIVATE = {
    "officer": EXEC | {"officer", "moderator", "esports-lounge-director"},
    "executive": EXEC,
    "event": EXEC | {"officer", "event-coordinator", "esports-lounge-director"},
    "media": EXEC | {"officer", "social-media-marketing-lead", "content-manager",
                      "graphic-designer", "broadcast-team"},
    "competitive": EXEC | {"officer", "team-captain"},
    "moderation": EXEC | {"moderator"},
    "staff-moderation": EXEC | {"officer", "moderator", "esports-staff"},
    "club-help-alerts": EXEC | {"officer"},
    "archive": ARCHIVE_STAFF,
    "archive-extra": ARCHIVE_STAFF,
    "collaboration": EXEC | {"officer", "event-coordinator"},
    "tabletop-collaboration": EXEC | {"officer", "event-coordinator", "tabletop-games-club"},
    "esports-staff": ESPORTS_STAFF,
    "staff-announcements": ESPORTS_STAFF,
    "staff-voice": ESPORTS_STAFF,
}
for _team in ("overwatch-team", "valorant-team", "marvel-rivals-team"):
    PRIVATE[_team] = EXEC | {"moderator", _team}

SELF = {"identity", "game", "notification", "pronoun", "volunteer"}
ALLOWED_MENTIONS = {"parse": [], "replied_user": False}
SNOWFLAKE = re.compile(r"\d{17,20}")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_pairs)


def unique_pairs(pairs):
    found = {}
    for key, value in pairs:
        if key in found:
            raise ValueError(f"Repeated JSON field: {key}")
        found[key] = value
    return found


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def digest(data):
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"),
                                     ensure_ascii=False).encode()).hexdigest()


def channel_map(cfg):
    return {ch["key"]: ch for category in cfg["categories"] for ch in category["channels"]}


def check_unique(items, field):
    values = [item[field] for item in items]
    if len(values) != len(set(values)):
        raise ValueError(f"Repeated configuration value for {field}.")


def load_config(path=ROOT / "config/server.json"):
    cfg = read_json(path)
    if cfg["guild_id"] != GUILD or cfg["builder_id"] != BUILDER:
        raise ValueError("Target and builder IDs must match the staging safety lock.")
    roles = {r["key"]: r for r in cfg["roles"]}
    cats = cfg["categories"]
    channels = channel_map(cfg)
    for sequence in (cfg["roles"], cats, [c for cat in cats for c in cat["channels"]]):
        for field in ("name", "key"):
            check_unique(sequence, field)
    names = [item["name"] for item in [*cats, *channels.values()]]
    previous_names = [ch["previous_name"] for ch in channels.values() if "previous_name" in ch]
    if len(set(previous_names)) != len(previous_names) or set(names) & set(previous_names):
        raise ValueError("Previous channel names must be unique and unused by the current configuration.")
    if len(roles) > 249 or len(channels) + len(cats) > 500:
        raise ValueError("Discord role or channel limit exceeded.")
    logo_hash = hashlib.sha256((ROOT / LOGO).read_bytes()).hexdigest()
    if cfg["icon_sha256"] != logo_hash:
        raise ValueError("The supplied server icon differs from the recorded original.")
    for cat in cats:
        if len(cat["channels"]) > 50:
            raise ValueError("Category contains too many channels.")
        for ch in cat["channels"]:
            if ch["type"] not in (0, 2, 5, 15) or len(ch.get("topic", "")) > 1024:
                raise ValueError(f"Invalid type or topic for {ch['key']}.")
            if "tags" in ch:
                tags = ch["tags"]
                if (ch["type"] != 15 or not isinstance(tags, list) or not 1 <= len(tags) <= 20
                        or any(not isinstance(tag, str) or not 1 <= len(tag.strip()) <= 20 for tag in tags)
                        or len(set(tags)) != len(tags)):
                    raise ValueError(f"Invalid forum tags for {ch['key']}.")
    for item in list(channels.values()) + cats:
        if item["policy"] not in {"read", "talk", "social", "ticket", *PRIVATE}:
            raise ValueError(f"Unknown access policy for {item['key']}.")
    if any(role not in roles for group in PRIVATE.values() for role in group):
        raise ValueError("An access-policy role is missing.")
    defaults = cfg["onboarding"]["defaults"]
    if (len(set(defaults)) != len(defaults) or len(defaults) < 7
            or any(channels[key]["policy"] not in ("talk", "read", "social", "ticket") for key in defaults)
            or sum(channels[key]["policy"] == "talk" for key in defaults) < 5):
        raise ValueError("Onboarding needs seven public defaults, five writable.")
    check_unique(cfg["onboarding"]["prompts"], "title")
    assets = emoji_assets()
    for prompt in cfg["onboarding"]["prompts"]:
        check_unique(prompt["options"], "title")
        for option in prompt["options"]:
            if "custom_emoji" in option and option["custom_emoji"] not in assets:
                raise ValueError(f"Missing custom emoji for {option['title']}.")
            if any(roles[key]["kind"] not in SELF or ROLE_BITS.get(key) for key in option["roles"]):
                raise ValueError("Unsafe self-selection mapping.")
            if any(channels[key]["policy"] in PRIVATE for key in option["channels"]):
                raise ValueError("Private channel included in onboarding.")
    for name, link in cfg["links"].items():
        if name == "stagingInvite" and link is None:
            continue
        u = urlsplit(link)
        if u.scheme != "https" or not u.hostname or u.username or u.password:
            raise ValueError(f"Invalid HTTPS resource: {name}.")
    for game in cfg["games"]:
        sources = [ROOT / item for item in game["art"]]
        if (not 1 <= len(sources) <= 2
                or any(not path.resolve().is_relative_to(ROOT) or path.suffix != ".png" or not path.is_file()
                       for path in sources)):
            raise ValueError(f"Missing local game artwork for {game['name']}.")
    equipment = cfg["lounge_equipment"]
    if (not isinstance(equipment["summary"], str) or not isinstance(equipment["specifications"], list)
            or any(not isinstance(row, str) for row in equipment["specifications"])
            or not 1 <= len("\n".join([equipment["summary"], *equipment["specifications"]])) <= 1024):
        raise ValueError("Use a short confirmed inventory in lounge_equipment.")
    return cfg


def overwrites(policy, ids, channel_type):
    def role(key, allow=0, deny=0):
        return {"id": ids[key], "type": 0, "allow": str(allow), "deny": str(deny)}
    if policy == "ticket":
        return [role("everyone", allow=bits("threads_send"), deny=bits("send", "threads_create", "threads_private")),
                *(role(key, allow=bits("threads_manage")) for key in sorted(TICKET_STAFF))]
    if policy == "archive":
        return [role("everyone", deny=bits("view") | POST),
                *(role(key, allow=bits("view", "history")) for key in sorted(PRIVATE[policy]))]
    if policy == "archive-extra":
        return [role("everyone", allow=bits("polls"), deny=bits("view")),
                *(role(key, allow=bits("view", "history")) for key in sorted(ARCHIVE_STAFF))]
    if policy == "staff-announcements":
        return [role("everyone", deny=bits("view") | POST),
                *(role(key, allow=bits("view", "history") | (P["send"] if key in TICKET_STAFF else 0))
                  for key in sorted(ESPORTS_STAFF))]
    if policy in ("read", "social"):
        entries = [role("everyone", deny=POST & ~P["react"])] + [
            role(key, allow=bits("send", "threads_send", "react")) for key in sorted(PUBLISHERS)
        ]
        if policy == "social":
            entries.append(role("social-feed", allow=bits("send", "embed", "attach")))
        return entries
    if policy == "staff-voice":
        return [role("everyone", deny=bits("view", "connect"))] + [
            role(key, allow=bits("view", "connect", "speak")) for key in sorted(PRIVATE[policy])
        ]
    if policy in PRIVATE:
        return [role("everyone", deny=bits("view"))] + [
            role(key, allow=bits("view", "send", "connect")) for key in sorted(PRIVATE[policy])
        ]
    if channel_type == 15:
        return [role("everyone", allow=bits("threads_send"))]
    return [role("everyone", allow=bits("polls"))] if channel_type == 0 else []


def officer_fields(cfg):
    return [
        {"name": group, "value": "\n".join(f"**{role}** · {name}" for role, name in officers)}
        for group, officers in cfg["roster"].items() if group != "term"
    ]
