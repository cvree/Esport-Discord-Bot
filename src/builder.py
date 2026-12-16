"""Read-only planning, approved staging writes, and independent verification."""

import argparse
import base64
from collections import Counter
from contextlib import contextmanager
from datetime import datetime, UTC
import hashlib
import json
from pathlib import Path
import re
import sys

from src.credentials import load_token
from src.model import (ALLOWED_MENTIONS, BUILDER, EMOJI_TYPES, EVERYONE, GUILD, LOGO, P, ROLE_BITS,
                       ROOT, SNOWFLAKE, TICKET_BOT, bits, channel_map, digest, emoji_assets, load_config, overwrites,
                       read_json, save_json)
from src.resources import ROSTER_TEAMS, TEAM_SERVERS, embed, resources
from src.rest import APIError, Rest

BASE = f"/guilds/{GUILD}"
BLUEPRINT = ROOT / "preview" / "offline-plan.json"
LIVE = ROOT / ".local" / "live-plan.json"
EMOJI_LIVE = ROOT / ".local" / "emoji-plan.json"
SUPPORT_LIVE = ROOT / ".local" / "support-plan.json"
TEAM_INVITES = ROOT / ".local" / "team-invites.json"
TEAM_ROSTERS = ROOT / ".local" / "team-rosters.json"
STREAMCORD = "375805687529209857"
STREAMCORD_POSTING = bits("view", "send", "embed", "attach", "external_emoji")
MANUAL = ["Rules Screening", "Server Guide: point the lounge task to #lounge-info and show #socials in the channel list",
          "Moderator 2FA", "Raid alerts and security review", "Officer and roster role assignment",
          "Social feed authorization", "Mobile and non-admin acceptance"]
TYPE = {0: "text", 2: "voice", 4: "category", 5: "announcement", 15: "forum"}
LEGACY_RESOURCE_EXCLUSIONS = {
    "esports-servers", "music-voice", "music-requests", "club-collaborating", "esports-staff",
    "staff-meetings", "media-planning", "media-drafts", "club-photos",
}
INVITE_PATTERN = r"(?i)(?:discord\.gg/|discord(?:app)?\.com/invite/)[a-z0-9-]+"


def load_team_invites(path=TEAM_INVITES):
    if not path.is_file():
        raise ValueError("Save the two team links in .local/team-invites.json before a connected run.")
    invites = read_json(path)
    if (not isinstance(invites, dict) or set(invites) != TEAM_SERVERS.keys()
            or any(not isinstance(url, str) or not re.fullmatch(r"https://discord\.gg/[A-Za-z0-9-]+", url)
                   for url in invites.values())):
        raise ValueError("Use the two approved discord.gg links in .local/team-invites.json.")
    return invites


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
        return [(x["name"], x.get("moderated", False)) for x in value or []]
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
            "onboarding": {}}
    if view["invites"]:
        raise ValueError("Revoke staging server invites in Discord before building; invite links stay out of backups.")
    try:
        view["onboarding"] = rest.request("GET", BASE + "/onboarding")
    except APIError as error:
        if error.status != 404 or "COMMUNITY" in guild["features"]:
            raise
    for key in resources(cfg):
        spec = channel_map(cfg)[key]
        ch = find_channel(channels, spec)
        if not ch:
            continue
        markers = []
        before = ""
        for _ in range(20):
            batch = rest.request("GET", f"/channels/{ch['id']}/messages?limit=100" + before)
            markers.extend({"id": m["id"], "embeds": m.get("embeds", []),
                            "components": m.get("components", [])}
                           for m in batch if m["author"]["id"] == BUILDER and any(
                               e.get("footer", {}).get("text", "").startswith(f"CSUCI resource · {key} · ")
                               for e in m.get("embeds", [])))
            if len(batch) < 100:
                break
            before = f"&before={batch[-1]['id']}"
        else:
            if not markers:
                raise ValueError(f"Review #{key} manually: no managed message found in 2,000 messages.")
        view["messages"][key] = markers
    return view


class Planner:
    def __init__(self, cfg, snapshot):
        self.cfg = cfg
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
        if key == "socials" and found:
            direct_access = {"id": STREAMCORD, "type": 1, "allow": str(STREAMCORD_POSTING), "deny": "0"}
            installed = any((role.get("tags") or {}).get("bot_id") == STREAMCORD for role in self.s["roles"])
            if installed and direct_access in found.get("permission_overwrites", []):
                desired["permission_overwrites"].append(direct_access)
        if kind == 2 and key in ("general-hangout", "gaming-lounge", "watch-party"):
            desired["permission_overwrites"] = [{"id": GUILD, "type": 0,
                                                  "allow": str(P["activities"]), "deny": "0"}]
        if kind != 4:
            desired["parent_id"] = parent
        if kind in (0, 5, 15):
            desired.update(topic=spec["topic"], nsfw=False)
        if kind == 15 and (key == "game-forum" or "tags" in spec):
            previous = {tag["name"]: tag for tag in (found or {}).get("available_tags", [])}
            names = [game["name"] for game in self.cfg["games"]] if key == "game-forum" else spec["tags"]
            desired["available_tags"] = [
                {"name": tag, "moderated": False, **({"id": previous[tag]["id"]} if tag in previous else {})}
                for tag in names
            ]
        if found:
            changes = patch_fields(found, desired)
            if found["type"] != kind:
                changes["type"] = kind
            if changes:
                self.add(f"Update {TYPE[kind]} {name}", "PATCH", f"/channels/{cid}", changes)
        else:
            self.add(f"Create {TYPE[kind]} {name}", "POST", BASE + "/channels",
                     dict(desired, type=kind), capture=cid)

    def guild_plan(self):
        guild = self.s["guild"]
        features = set(guild["features"]) | {"COMMUNITY"}
        body = {"features": sorted(features), "verification_level": max(guild.get("verification_level", 0), 2),
                "explicit_content_filter": 2, "default_message_notifications": 1,
                "rules_channel_id": self.channels["rules"],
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

    def automod(self):
        for name, trigger, metadata in [("CSUCI · Discord invite ads", 1, {"regex_patterns": [INVITE_PATTERN]}),
                                        ("CSUCI · Spam content", 3, {}),
                                        ("CSUCI · Harassment presets", 4, {"presets": [2, 3]}),
                                        ("CSUCI · Mention spam", 5, {"mention_total_limit": 5,
                                                                     "mention_raid_protection_enabled": True})]:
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
            if trigger == 1:
                block["metadata"] = {"custom_message": "Ask an officer before sharing a Discord invite. Team links are in #esports-servers."}
            desired = {"name": name, "enabled": True, "event_type": 1, "trigger_metadata": metadata,
                       "actions": [block, {"type": 2, "metadata":
                                                 {"channel_id": self.channels["moderation-alerts"]}}],
                       "exempt_roles": [], "exempt_channels": []}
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
        self.plan_emojis()
        for file in sorted((ROOT / "stickers").glob("*.png")):
            name = "Dolphin " + file.stem.removeprefix("dolphin_").replace("_", " ").title()
            if not choose(self.s["stickers"], name):
                self.add(f"Upload sticker {name}", "POST", BASE + "/stickers",
                         {"name": name, "description": f"CSUCI Clubhouse mascot: {name[8:]}", "tags": "🐬"},
                         file=str(file.relative_to(ROOT)), upload="sticker")

    def messages(self):
        for key, spec in resources(self.cfg).items():
            title, _, graphic, links = spec
            item = embed(self.cfg, key, spec)
            file = ROOT / "graphics" / "export" / f"{graphic}.png" if graphic else None
            if file:
                item["image"] = {"url": f"attachment://{file.name}"}
            body = {"embeds": [item], "allowed_mentions": ALLOWED_MENTIONS,
                    "components": [{"type": 1, "components":
                                    [{"type": 2, "style": 5, "label": name, "url": url}
                                     for name, url in links]}] if links else []}
            file_hash = hashlib.sha256(file.read_bytes()).hexdigest() if file else None
            signature = resource_signature(body, file_hash, self.channels)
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
                if not any(e.get("footer") in (item["footer"], legacy_footer) for e in old["embeds"]):
                    body["attachments"] = [{"id": 0, "filename": file.name}] if file else []
                    self.add(f"Update resource: {title}", "PATCH", route + f"/{old['id']}", body,
                             file=str(file.relative_to(ROOT)) if file else None, upload="message")
            else:
                body.update(nonce=signature, enforce_nonce=True)
                if file:
                    body["attachments"] = [{"id": 0, "filename": file.name}]
                self.add(f"Post resource: {title}", "POST", route, body,
                         file=str(file.relative_to(ROOT)) if file else None, upload="message")

    def build(self, *, live, icon=False):
        self.roles_plan()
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


def resource_signature(body, file_hash, channels):
    linked = {key for item in body["embeds"] for key in LINK.findall(item.get("description", ""))}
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


def execute(plan, planner, rest):
    ids = {}
    for idx, action in enumerate(plan["actions"], 1):
        route = substitute(action["route"], ids, planner.channels)
        body = substitute(action["body"], ids, planner.channels)
        file = ROOT / action["file"] if "file" in action else None
        upload = action.get("upload")
        if file and hashlib.sha256(file.read_bytes()).hexdigest() != action["sha256"]:
            raise ValueError("An asset changed after the live dry run.")
        if upload in ("emoji", "icon"):
            field, mime = ("image", EMOJI_TYPES[file.suffix]) if upload == "emoji" else ("icon", "jpeg")
            body[field] = f"data:image/{mime};base64," + base64.b64encode(file.read_bytes()).decode()
            file = None
        # Hash rendered resources against resolved channel IDs so an immediate rerun is clean.
        if "/messages" in route:
            item = body["embeds"][0]
            old = item["footer"]["text"]
            template = dict(action["body"])
            template.pop("nonce", None)
            template.pop("enforce_nonce", None)
            template.pop("attachments", None)
            template["embeds"] = [dict(template["embeds"][0])]
            template["embeds"][0].pop("footer", None)
            rendered_ids = {k: ids.get(v, v) for k, v in planner.channels.items()}
            signature = resource_signature(template, action.get("sha256"), rendered_ids)
            item["footer"]["text"] = old.rsplit(" · ", 1)[0] + " · " + signature
            if "nonce" in body:
                body["nonce"] = signature
        log("write-start", step=idx, label=action["label"])
        result = rest.request(action["method"], route, body, file=file, sticker=upload == "sticker",
                              nonce_safe="enforce_nonce" in body if isinstance(body, dict) else False)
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
    scope.add_argument("--emojis-only", action="store_true",
                       help="Only upload the supplied emojis and update the game picker icons.")
    scope.add_argument("--support-only", action="store_true",
                       help="Only update support, media and archive channels.")
    parser.add_argument("--set-icon-if-empty", action="store_true",
                        help="Include the supplied icon only when the staging icon slot is empty.")
    args = parser.parse_args()
    cfg = load_config()
    scoped = args.emojis_only or args.support_only
    if scoped and (args.mode == "offline" or args.set_icon_if_empty):
        parser.error("Use a scoped update with preview, apply, or verify.")
    if args.mode == "offline":
        plan = Planner(cfg, empty_snapshot()).build(live=False, icon=args.set_icon_if_empty)
        save_json(BLUEPRINT, plan)
        print(f"{len(plan['actions'])} simulated actions. Full preview: {BLUEPRINT}")
        return
    if not scoped:
        cfg["team_invites"] = load_team_invites()
        cfg["team_rosters"] = load_team_rosters()
    dolphin_setup = ROOT / ".local/dolphin.json"
    if not args.emojis_only and dolphin_setup.exists():
        dolphin = read_json(dolphin_setup)["application_id"]
        if dolphin == BUILDER or not SNOWFLAKE.fullmatch(dolphin):
            raise ValueError("Check the saved DOLPHIN application ID before applying channel permissions.")
        cfg["dolphin_id"] = dolphin
    if args.support_only and "dolphin_id" not in cfg:
        raise ValueError("Connect DOLPHIN before deploying the ticket channel.")
    token = load_token("builder")
    reader = Rest(token)
    live_file = SUPPORT_LIVE if args.support_only else EMOJI_LIVE if args.emojis_only else LIVE
    read_snapshot = inspect_support if args.support_only else inspect_emojis if args.emojis_only else inspect

    def make_plan(planner):
        if args.support_only:
            return planner.build_support_update()
        if args.emojis_only:
            return planner.build_emoji_update()
        return planner.build(live=True, icon=args.set_icon_if_empty)

    def verify_live(prior_icon=None):
        if not scoped:
            verify(reader, cfg, prior_icon, enforce_icon=(args.mode == "apply" and not args.set_icon_if_empty))
            return
        snapshot = read_snapshot(reader, cfg)
        if make_plan(Planner(cfg, snapshot))["actions"] or (prior_icon and snapshot["guild"].get("icon") != prior_icon):
            raise ValueError("Discord verification found remaining changes or a changed server icon.")
        print("Discord verified the support, media and archive changes." if args.support_only
              else "Discord verified the server emojis and game picker icons.")

    if args.mode == "apply":
        with build_lock():
            old = read_json(live_file)
            snapshot = read_snapshot(reader, cfg)
            planner = Planner(cfg, snapshot)
            plan = make_plan(planner)
            if not args.approval or args.approval != old["approval"] or plan != old:
                raise ValueError("The approval is missing or the live plan changed. Run and review a new preview.")
            backup = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ") + ".json"
            for message in snapshot.get("messages", {}).get("esports-servers", []):
                message.pop("components", None)
            for message in snapshot.get("messages", {}).get("team-information", []):
                for item in message["embeds"]:
                    item.pop("fields", None)
            save_json(ROOT / "backups" / backup, snapshot)
            execute(plan, planner, Rest(token, writable=True))
            verify_live(snapshot["guild"].get("icon"))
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
