import asyncio
from copy import deepcopy
from email.message import Message
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import re
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, Mock, patch
from urllib.error import HTTPError
from urllib.parse import parse_qs, urlsplit, unquote

from PIL import Image
import discord

from src import instagram
from src.builder import (BASE, GIVEAWAY_PATTERNS, INVITE_PATTERN, JOCKIE_MUSIC, STREAMCORD, STREAMCORD_POSTING, Planner,
                         archive_overwrites, empty_snapshot, execute, inspect,
                         jockie_installed,
                         load_team_invites, load_team_rosters, picker_scope_is_safe)
from src.credentials import BUILDER_ID, TARGET, TOKEN_PATTERN
from src.dolphin import COMMANDS, Dolphin, TriviaView, public_clip
from src.lfg import ClubStore, cleaned, start_time
from src.model import (BUILDER, EVERYONE, GUILD, LOGO, P, PRIVATE, ROOT, SELF, TICKET_BOT, channel_map,
                       load_config, overwrites, read_json, save_json)
from src.resources import ROSTER_TEAMS, embed, resource_embeds, resources
from src.rest import APIError, Rest
from src.role_picker import RolePicker, panel_options
from src.setup_dolphin import check_install, install_url
from src.tickets import INTRO, TicketDesk, ticket_name


class StructureTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()

    def test_rules_embed_has_server_and_lab_policies_within_discord_limits(self):
        cards = resource_embeds(self.cfg, 'rules', resources(self.cfg)['rules'])
        self.assertEqual([card['title'] for card in cards], ['Server Rules', 'CSUCI Esports Lab Rules'])
        self.assertIn('NSFW', cards[0]['description'])
        self.assertIn('prior approval', cards[0]['description'])
        fields = cards[1]['fields']
        self.assertEqual(len(fields), 7)
        self.assertTrue(all(0 < len(field['value']) <= 1024 for field in fields))
        self.assertLessEqual(sum(len(card['title']) + len(card.get('description', '')) for card in cards)
                             + sum(len(field['name']) + len(field['value']) for field in fields), 5900)
        self.assertNotRegex(json.dumps(cards), r'(?i)\b(?:Chris|Connor)\b')

    def test_giveaway_filter_keeps_ordinary_club_conversation_available(self):
        scamy = ['Free Discord Nitro! https://example.invalid/claim',
                 'Enter our giveaway https://example.invalid/entry',
                 "You've won! https://example.invalid/prize", 'Free Robux — DM me']
        ordinary = ['Free pizza for the campus event.', 'Please ask an officer before running a giveaway.',
                    'I bought a Steam gift card for a friend.']
        for message in scamy + ordinary:
            self.assertEqual(any(re.search(pattern, message) for pattern in GIVEAWAY_PATTERNS), message in scamy)

    def test_archive_blocks_public_and_individual_view_grants(self):
        public = {'id': GUILD, 'type': 0, 'allow': str(P['polls']), 'deny': '0'}
        individual = {'id': '900', 'type': 1, 'allow': str(P['view']), 'deny': '0'}
        staff = '800'
        desired = {row['id']: row for row in archive_overwrites([public, individual], {staff}, grant_staff=True)}
        self.assertEqual(int(desired[GUILD]['allow']), P['polls'])
        self.assertTrue(int(desired[GUILD]['deny']) & P['view'])
        self.assertTrue(int(desired[staff]['allow']) & P['view'])
        self.assertNotIn('900', desired)
        restricted = archive_overwrites([desired[GUILD]], {staff})
        self.assertNotIn(staff, {row['id'] for row in restricted})

    def test_configuration_parses_design(self):
        self.assertEqual(len(self.cfg["games"]), 13)
        self.assertEqual(len(self.cfg["competitive"]), 3)
        prompts = self.cfg["onboarding"]["prompts"]
        self.assertEqual(len(prompts), 6)
        game_roles = {role["key"] for role in self.cfg["roles"] if role["kind"] == "game"}
        selected = {r for p in prompts for opt in p["options"] for r in opt["roles"]}
        self.assertEqual(game_roles, {g["role"] for g in self.cfg["games"]})
        self.assertTrue(game_roles <= selected)
        self.assertTrue(all(ch in channel_map(self.cfg) for ch in resources(self.cfg)))

    def test_other_server_and_duplicate_config_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "config.json"
            cfg = deepcopy(self.cfg)
            cfg["guild_id"] = "123456789012345678"
            save_json(target, cfg)
            with self.assertRaisesRegex(ValueError, "safety lock"):
                load_config(target)
            cfg["guild_id"] = GUILD
            cfg["roles"].append(cfg["roles"][0])
            save_json(target, cfg)
            with self.assertRaisesRegex(ValueError, "Repeated"):
                load_config(target)
            target.write_text('{"a":1,"a":2}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Repeated JSON"):
                read_json(target)

    def test_public_defaults_five_writable(self):
        channels = channel_map(self.cfg)
        defaults = self.cfg["onboarding"]["defaults"]
        self.assertGreaterEqual(sum(channels[k]["policy"] == "talk" for k in defaults), 5)
        self.assertTrue(EVERYONE & P["view"] and EVERYONE & P["send"])
        for danger in ("admin", "role", "invite", "mass_mention", "webhooks", "channels"):
            self.assertFalse(EVERYONE & P.get(danger, P["roles"]), danger)

    def test_private_competitive_and_staff_isolation(self):
        ids = {"everyone": GUILD} | {r["key"]: r["key"] for r in self.cfg["roles"]}
        self_select = {r["key"] for r in self.cfg["roles"] if r["kind"] in SELF}
        for policy, allowed in PRIVATE.items():
            table = overwrites(policy, ids, 0)
            self.assertEqual(int(table[0]["deny"]) & P["view"], P["view"])
            self.assertEqual({entry["id"] for entry in table[1:]}, allowed)
            self.assertTrue(allowed.isdisjoint(self_select | {"verified-club-member"}))
        for team in self.cfg["competitive"]:
            roster = {r["roster_role"] for r in self.cfg["competitive"]}
            self.assertEqual(PRIVATE[team["roster_role"]] & roster, {team["roster_role"]})

    def test_read_only_and_notification_role_isolation(self):
        plan = Planner(self.cfg, empty_snapshot()).build(live=False)
        every = plan["actions"][0]["body"]
        self.assertEqual(int(every["permissions"]), EVERYONE)
        role_kinds = {r["name"]: r["kind"] for r in self.cfg["roles"]}
        for action in plan["actions"]:
            if action["label"].startswith("Create role") and role_kinds[action["body"]["name"]] in SELF:
                self.assertEqual(action["body"]["permissions"], "0")
                self.assertFalse(action["body"]["mentionable"])
        onboarding = next(a["body"] for a in plan["actions"] if a["route"].endswith("/onboarding"))
        external_id = [p["id"] for p in onboarding["prompts"]] + [
            o["id"] for p in onboarding["prompts"] for o in p["options"]]
        self.assertEqual(len(external_id), len(set(external_id)))

    def test_bots_role_only_groups_members_in_the_sidebar(self):
        plan = Planner(self.cfg, empty_snapshot()).build(live=False)
        role = next(action["body"] for action in plan["actions"] if action["label"] == "Create role Bots")
        self.assertEqual(role["permissions"], "0")
        self.assertTrue(role["hoist"])
        self.assertFalse(role["mentionable"])
        choices = {key for question in self.cfg["onboarding"]["prompts"]
                   for option in question["options"] for key in option["roles"]}
        self.assertNotIn("bots", choices)

    def test_member_tiers_and_tabletop_access(self):
        tiers = [role["key"] for role in self.cfg["roles"] if role.get("hoist")]
        self.assertEqual(tiers, ["president", "officer", "members", "bots"])
        identity = self.cfg["onboarding"]["prompts"][0]
        self.assertTrue(identity["required"] and identity["in_onboarding"])
        self.assertTrue(all("members" in choice["roles"] for choice in identity["options"]))
        channels = channel_map(self.cfg)
        self.assertEqual(channels["tabletop-games-club"]["policy"], "tabletop-collaboration")
        self.assertEqual({key for key, roles in PRIVATE.items() if "tabletop-games-club" in roles},
                         {"tabletop-collaboration"})
        self.assertEqual({key for key, roles in PRIVATE.items() if "esports-staff" in roles},
                         {"esports-staff", "staff-announcements", "staff-voice", "staff-moderation", "archive", "archive-extra"})

    def test_offline_plan_constrains_target_and_icon(self):
        plan = Planner(self.cfg, empty_snapshot()).build(live=False)
        self.assertEqual(plan["guild_id"], GUILD)
        self.assertTrue(all(a["route"].startswith((BASE, "/channels/")) for a in plan["actions"]))
        self.assertTrue(all(a.get("upload") != "icon" for a in plan["actions"]))
        snap = empty_snapshot()
        snap["guild"]["icon"] = "uploaded"
        self.assertTrue(all(a.get("upload") != "icon"
                            for a in Planner(self.cfg, snap).build(live=True, icon=True)["actions"]))

    def test_duplicate_live_objects_fail_closed(self):
        snapshot = empty_snapshot()
        snapshot["channels"] = [dict(id=str(i), type=0, name="welcome") for i in (4, 5)]
        with self.assertRaisesRegex(ValueError, "duplicate"):
            Planner(self.cfg, snapshot).build(live=True)

    def test_polished_assets_loop_and_staff_voice_is_private(self):
        from src.resources import ANIMATED_INTROS, art_path
        for key in ANIMATED_INTROS:
            graphic = ROOT / "graphics/export" / art_path(f"channel-intros/{key}")
            with Image.open(graphic) as animation:
                self.assertEqual(animation.info["loop"], 0)
                self.assertGreater(animation.n_frames, 12)
                self.assertEqual(animation.size, (960, 480))
            self.assertLess(graphic.stat().st_size, 10 * 1024 * 1024)
        ids = {key: key for key in PRIVATE["staff-voice"] | {"everyone"}}
        access = {entry["id"]: entry for entry in overwrites("staff-voice", ids, 2)}
        self.assertEqual(int(access["everyone"]["deny"]), P["view"] | P["connect"])
        self.assertTrue(int(access["esports-staff"]["allow"]) & P["speak"])
        self.assertNotIn("members", access)

    def test_welcome_and_team_directory_use_current_resources(self):
        cards = resources(self.cfg)
        self.assertIn("[[introductions]]", cards["welcome"][1])
        self.assertIn("[[esports-servers]]", cards["introductions"][1])
        self.assertEqual(cards["esports-servers"][3], [])
        self.assertEqual(cards["join-the-club"][3][0][1],
                         "https://csuci.campuslabs.com/engage/organization/csuci-esports")
        self.assertNotIn("stats", self.cfg["links"])
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "team-invites.json"
            invites = {"overrivals": "https://discord.gg/example-a", "valorant": "https://discord.gg/example-b"}
            save_json(path, invites)
            self.cfg["team_invites"] = load_team_invites(path)
            self.assertEqual([url for _, url in resources(self.cfg)["esports-servers"][3]], list(invites.values()))
            save_json(path, dict(invites, valorant="https://another.example/invite"))
            with self.assertRaisesRegex(ValueError, "approved discord.gg"):
                load_team_invites(path)

    def test_socials_and_rosters(self):
        cards = resources(self.cfg)
        self.assertEqual(cards["socials"][3][0][0], "Instagram")
        self.assertNotIn("fields", embed(self.cfg, "team-information", cards["team-information"]))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "rosters.json"
            rosters = {"term": "Fall 2026", "teams": {key: {"main": ["Player"], "substitutes": ["Sub"]}
                                               for key in ROSTER_TEAMS}}
            save_json(path, rosters)
            self.cfg["team_rosters"] = load_team_rosters(path)
            info, *teams = resource_embeds(self.cfg, "team-information", cards["team-information"])
            self.assertIn("Fall 2026 rosters", info["title"])
            self.assertIn("[[esports-servers]]", info["description"])
            self.assertEqual(len(teams), 3)
            self.assertEqual(len({team["color"] for team in teams}), 3)
            self.assertTrue(all([f["name"] for f in team["fields"]] == ["Starting lineup", "Substitutes"]
                                for team in teams))
            self.assertFalse(cards["team-information"][3])
            rosters["teams"]["overwatch"]["main"] = ["@everyone"]
            save_json(path, rosters)
            with self.assertRaisesRegex(ValueError, "without mentions"):
                load_team_rosters(path)

    def test_app_id_checked_before_guild_api(self):
        rest = Mock()
        rest.request.return_value = {"id": "123456789012345678", "bot": True}
        with self.assertRaisesRegex(ValueError, "credential"):
            inspect(rest, self.cfg)
        rest.request.assert_called_once_with("GET", "/users/@me")


class FakeDiscord:
    """Minimal remote model with server-generated IDs and onboarding response format."""

    def __init__(self, state, *, interrupt=None):
        self.state = state
        self.count = 500000000000000000
        self.interrupt = interrupt
        self.calls = []

    def make(self, body, **extra):
        self.count += 1
        return {"id": str(self.count), **body, **extra}

    def request(self, method, route, body, **kwargs):
        self.calls.append((method, route))
        if self.interrupt and len(self.calls) == self.interrupt:
            raise RuntimeError("simulated interruption")
        s, p = self.state, deepcopy(body)
        if route == BASE:
            s["guild"].update(p)
            return s["guild"]
        if route.startswith(BASE + "/roles"):
            if method == "POST":
                row = self.make(p, position=1, managed=False)
                s["roles"].append(row)
                return row
            if isinstance(p, list):
                for row in p:
                    next(r for r in s["roles"] if r["id"] == row["id"]).update(row)
            else:
                next(r for r in s["roles"] if r["id"] == route.split("/")[-1]).update(p)
            return None
        if route.startswith(BASE + "/auto-moderation/rules"):
            if method == "POST":
                s["rules"].append(self.make(p))
            else:
                next(r for r in s["rules"] if r["id"] == route.split("/")[-1]).update(p)
            return None
        if route == BASE + "/channels":
            if method == "POST":
                if p["type"] in (5, 15):
                    assert "COMMUNITY" in s["guild"]["features"], p["name"]
                if p.get("parent_id"):
                    assert any(c["id"] == p["parent_id"] and c["type"] == 4
                               for c in s["channels"]), p["name"]
                if "available_tags" in p:
                    p["available_tags"] = [self.make(tag) for tag in p["available_tags"]]
                row = self.make(p, position=len(s["channels"]))
                s["channels"].append(row)
                return row
            for row in p:
                next(c for c in s["channels"] if c["id"] == row["id"]).update(row)
            return None
        if route == BASE + "/onboarding":
            for prompt in p["prompts"]:
                assert len(prompt["options"]) <= 8, prompt["title"]
                for option in prompt["options"]:
                    emoji_id = option.pop("emoji_id")
                    emoji_name = option.pop("emoji_name")
                    animated = option.pop("emoji_animated")
                    if emoji_id:
                        assert any(emoji["id"] == emoji_id and emoji["name"] == emoji_name
                                   for emoji in s["emojis"])
                    option["emoji"] = {"id": emoji_id, "name": emoji_name, "animated": animated}
            s["onboarding"] = p
            return None
        if route == BASE + "/widget":
            s["widget"].update(p)
            return None
        if route in (BASE + "/stickers", BASE + "/emojis"):
            row = self.make({"name": p["name"]})
            if route.endswith("/emojis"):
                row["animated"] = p["image"].startswith("data:image/gif;base64,")
            s[route.split("/")[-1]].append(row)
            return row
        if "/messages" in route:
            marker, key, _ = p["embeds"][0]["footer"]["text"].split(" · ")
            if marker == "CSUCI guide art":
                guide = next(thread for thread in s["forums"][key] if thread["id"] == route.split("/")[-1])
                guide["starter_embeds"] = p["embeds"]
                return guide
            row = self.make({"embeds": p["embeds"], "components": p["components"]})
            s["messages"][key] = [row]
            return row
        if "/permissions/" in route:
            _, _, channel_id, _, target = route.split("/")
            entries = next(c for c in s["channels"] if c["id"] == channel_id)["permission_overwrites"]
            entries[:] = [row for row in entries if row["id"] != target]
            entries.append(dict(p, id=target))
            return None
        if route.startswith("/channels/"):
            next(c for c in s["channels"] if c["id"] == route.split("/")[-1]).update(p)
            return None
        raise AssertionError(route)


class BuilderIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load_config()
        self.state = empty_snapshot()
        self.state["guild"]["name"] = self.cfg["name"]
        self.state["guild"]["icon"] = "existing-logo"

    def run_once(self, server):
        planner = Planner(self.cfg, self.state)
        plan = planner.build(live=True)
        with patch("src.builder.log"), patch("builtins.print"):
            execute(plan, planner, server)
        return plan

    def test_fake_discord_first_run_and_noop_rerun(self):
        server = FakeDiscord(self.state)
        plan = self.run_once(server)
        self.assertGreater(len(plan["actions"]), 100)
        self.assertEqual(self.state["guild"]["icon"], "existing-logo")
        self.assertEqual(Planner(self.cfg, self.state).build(live=True)["actions"], [])

    def test_support_update_moves_existing_channels_and_keeps_onboarding_roles(self):
        self.cfg["dolphin_id"] = "100000000000000999"
        server = FakeDiscord(self.state)
        self.run_once(server)
        channels = {channel["name"]: channel for channel in self.state["channels"]}
        media, archived = channels["media-chat"], channels["outdated-club-info"]
        media["parent_id"] = channels["Broadcast and Media"]["id"]
        archived["parent_id"] = channels["Officers and Staff"]["id"]
        onboarding = self.state["onboarding"]
        onboarding["default_channel_ids"].remove(channels["game-night-chat"]["id"])
        original = deepcopy(onboarding["prompts"])
        planner = Planner(self.cfg, self.state)
        plan = planner.build_support_update()
        self.assertEqual(len(plan["actions"]), 3)
        with patch("src.builder.log"), patch("builtins.print"):
            execute(plan, planner, server)
        self.assertEqual(media["parent_id"], channels["Media Making"]["id"])
        self.assertEqual(archived["parent_id"], channels["Archive/Extra"]["id"])
        self.assertEqual(self.state["onboarding"]["prompts"], original)
        self.assertEqual(Planner(self.cfg, self.state).build_support_update()["actions"], [])
        ticket = channels["get-help"]["permission_overwrites"]
        self.assertEqual(int(ticket[0]["deny"]) & P["send"], P["send"])
        self.assertEqual(int(ticket[0]["allow"]) & P["threads_send"], P["threads_send"])
        self.assertEqual(ticket[-1], {"id": self.cfg["dolphin_id"], "type": 1, "allow": str(TICKET_BOT), "deny": "0"})
        everyone = archived["permission_overwrites"][0]
        self.assertEqual(int(everyone["deny"]) & (P["view"] | P["send"]), P["view"] | P["send"])

    def test_presentation_preserves_role_properties_and_existing_forum_tags(self):
        server = FakeDiscord(self.state)
        self.run_once(server)
        channels = {channel["name"]: channel for channel in self.state["channels"]}
        forum = channels["game-forum"]
        tags = deepcopy(forum["available_tags"])
        overwatch = next(role for role in self.state["roles"] if role["name"] == "Game · Overwatch")
        overwatch["colors"]["primary_color"] = 0
        forum["available_tags"][0]["emoji_id"] = None
        meeting = channels["staff-meetings"]
        meeting["parent_id"] = channels["Staff Moderation"]["id"]
        self.state["messages"]["esports-servers"][0]["embeds"][0]["footer"]["text"] = "old"
        plan = Planner(self.cfg, self.state).build_presentation_update()
        self.assertEqual(len(plan["actions"]), 4)
        self.assertEqual(set(plan["actions"][0]["body"]), {"colors"})
        expected = next(a for a in plan["actions"] if a["label"] == "Update resource: Join our team servers")
        self.assertEqual(expected["body"]["embeds"][1]["image"]["url"], "attachment://marvel-rivals.webp")
        original_request = server.request
        deferred = []

        def block_role_edit(method, route, body, **kwargs):
            if route == plan["actions"][0]["route"]:
                raise APIError(method, route, 403, 50013)
            return original_request(method, route, body, **kwargs)

        with patch.object(server, "request", side_effect=block_role_edit), patch("src.builder.log"), patch("builtins.print"):
            execute(plan, Planner(self.cfg, self.state), server, deferred_colors=deferred)
        self.assertEqual(deferred, [plan["actions"][0]])
        remaining = Planner(self.cfg, self.state).build_presentation_update()
        self.assertEqual(remaining["actions"], deferred)
        with patch("src.builder.log"), patch("builtins.print"):
            execute(remaining, Planner(self.cfg, self.state), server)
        self.assertEqual(forum["available_tags"], tags)
        self.assertEqual(meeting["parent_id"], channels["Officers and Staff"]["id"])
        self.assertFalse(Planner(self.cfg, self.state).build_presentation_update()["actions"])

    def test_presentation_clears_only_confirmed_deleted_onboarding_channels(self):
        server = FakeDiscord(self.state)
        self.run_once(server)
        onboarding = self.state["onboarding"]
        deleted = "100000000000006891"
        onboarding["default_channel_ids"].append(deleted)
        title = "What brings you to CSUCI Esports?"
        prompt = next(p for p in onboarding["prompts"] if p["title"] == title)
        choice = prompt["options"][0]
        channels = [*choice["channel_ids"]]
        choice["channel_ids"].append(deleted)
        casual = next(o for o in prompt["options"] if o["title"] == "Play casually")
        casual_destination = casual["channel_ids"].copy()
        casual["channel_ids"] = [deleted]
        self.state["deleted_onboarding_channels"] = [deleted]
        actions = Planner(self.cfg, self.state).build_presentation_update()["actions"]
        self.assertEqual(len(actions), 1)
        updated = actions[0]["body"]
        self.assertEqual(updated["default_channel_ids"], onboarding["default_channel_ids"][:-1])
        revised = next(p for p in updated["prompts"] if p["title"] == title)["options"][0]
        self.assertEqual(revised["channel_ids"], channels)
        self.assertEqual(revised["role_ids"], choice["role_ids"])
        fallback = next(o for p in updated["prompts"] for o in p["options"] if o["title"] == "Play casually")
        self.assertEqual(fallback["channel_ids"], casual_destination)
        self.assertEqual(fallback["role_ids"], [])

    def test_channel_intros_reuse_existing_messages_and_skip_special_channels(self):
        server = FakeDiscord(self.state)
        self.run_once(server)
        games = next(channel for channel in self.state["channels"] if channel["name"] == "Games")
        self.state["channels"].append({"id": "100000000000000998", "name": "overwatch", "type": 0,
                                       "parent_id": games["id"]})
        planner = Planner(self.cfg, self.state)
        plan = planner.build_channel_intros()
        self.assertTrue(plan["actions"])
        self.assertTrue(all("channel-intros" in action["file"] for action in plan["actions"]))
        self.assertTrue(any(Path(action["file"]).name == "overwatch.png" for action in plan["actions"]))
        excluded = {planner.channels[key] for key in ("staff-meetings", "game-forum", "get-help", "outdated-club-info")}
        self.assertTrue(all(action["route"].split("/")[2] not in excluded for action in plan["actions"]))
        with patch("src.builder.log"), patch("builtins.print"):
            execute(plan, planner, server)
        self.assertFalse(Planner(self.cfg, self.state).build_channel_intros()["actions"])
        self.state["forums"] = {"staff-meetings": []}
        guides = Planner(self.cfg, self.state).build_channel_intros()["actions"]
        self.assertEqual(len(guides), 1)
        self.assertTrue(guides[0]["route"].endswith("/threads"))
        self.assertEqual(guides[0]["body"]["message"]["embeds"][0]["image"]["url"],
                         "attachment://staff-meetings.png")
        thread_id = "100000000000000997"
        thread = {"id": thread_id, "owner_id": BUILDER, "name": guides[0]["body"]["name"],
                  "starter_embeds": [], "thread_metadata": {"archived": True}}
        self.state["forums"]["staff-meetings"].append(thread)
        self.assertEqual(Planner(self.cfg, self.state).build_channel_intros()["archived_guides"], ["staff-meetings"])
        thread["thread_metadata"]["archived"] = False
        planner = Planner(self.cfg, self.state)
        refreshed = planner.build_channel_intros()
        self.assertEqual(len(refreshed["actions"]), 1)
        self.assertEqual(refreshed["actions"][0]["route"], f"/channels/{thread_id}/messages/{thread_id}")
        with patch("src.builder.log"), patch("builtins.print"):
            execute(refreshed, planner, server)
        self.assertFalse(Planner(self.cfg, self.state).build_channel_intros()["actions"])

    def test_staff_structure_only_retires_named_channels_and_protects_archive_polls(self):
        server = FakeDiscord(self.state)
        self.run_once(server)
        rows = self.state["channels"]
        names = {row["name"]: row for row in rows}
        officers, archive = names["Officers and Staff"], names["Archive/Extra"]
        old_staff = server.make({"type": 4, "name": "Esports Staff"}, position=80)
        activities = server.make({"type": 4, "name": "Community Activities"}, position=81)
        obsolete = [server.make({"type": 0, "name": name, "parent_id": activities["id"]}, position=82 + i)
                    for i, name in enumerate(("bot-commands", "trivia"))]
        rows.extend([old_staff, activities, *obsolete])
        rows.remove(names["Staff Moderation"])
        names["esports-staff"]["parent_id"] = old_staff["id"]
        for key in ("moderation-alerts", "club-help-alerts"):
            names[key]["parent_id"] = officers["id"]
        for key in ("moderation-logs", "bot-management"):
            names[key]["parent_id"] = archive["id"]
        names["community-polls"]["permission_overwrites"] = []
        self.state["retired"] = {row["name"]: {"messages": 0, "member_messages": 0, "latest": None}
                                 for row in obsolete}
        self.state["automod_count"] = 4
        self.state["jockie_roles"] = []
        plan = Planner(self.cfg, self.state).build_staff_structure()
        deletes = {action["route"] for action in plan["actions"] if action["method"] == "DELETE"}
        self.assertEqual(deletes, {f"/channels/{row['id']}" for row in [*obsolete, old_staff, activities]})
        poll = next(action for action in plan["actions"] if "community-polls" in action["label"])
        self.assertEqual(poll["route"], f"/channels/{names['community-polls']['id']}")
        self.assertTrue(int(poll["body"]["permission_overwrites"][0]["deny"]) & P["view"])
        self.assertFalse(any("/roles" in action["route"] for action in plan["actions"]))

    def test_join_the_club_keeps_registration_first_and_review_hides_invites(self):
        server = FakeDiscord(self.state)
        self.run_once(server)
        invites = {"overrivals": "https://example.invalid/overrivals",
                   "valorant": "https://example.invalid/valorant"}
        self.cfg["team_invites"] = invites
        planner = Planner(self.cfg, self.state)
        plan = planner.build_join_the_club()
        action, = plan["actions"]
        self.assertNotIn("example.invalid", json.dumps(plan))
        self.assertEqual(action["method"], "PATCH")
        self.assertEqual(action["body"]["attachments"][0]["filename"], "join-the-club.gif")
        embed = action["body"]["embeds"][0]
        self.assertTrue(all(team in embed["description"] for team in ("Overwatch", "Marvel Rivals", "VALORANT")))
        with patch("src.builder.log"), patch("builtins.print"):
            execute(plan, planner, server)
        rows = self.state["messages"]["join-the-club"][0]["components"]
        self.assertEqual(rows[0]["components"][0]["label"], "Join in CI Sync")
        self.assertEqual([button["url"] for button in rows[1]["components"]], list(invites.values()))
        self.assertFalse(Planner(self.cfg, self.state).build_join_the_club()["actions"])

    def test_competitive_roster_dry_run_keeps_display_names_private(self):
        server = FakeDiscord(self.state)
        self.run_once(server)
        self.cfg["team_rosters"] = {"term": "Fall 2026", "teams": {
            key: {"main": ["Synthetic Starter"], "substitutes": ["Synthetic Substitute"]}
            for key in ROSTER_TEAMS
        }}
        planner = Planner(self.cfg, self.state)
        plan = planner.build_competitive_rosters()
        self.assertEqual(len(plan["actions"]), 1)
        self.assertNotIn("Synthetic Starter", json.dumps(plan))
        self.assertIn("@roster:", json.dumps(plan))
        with patch("src.builder.log"), patch("builtins.print"):
            execute(plan, planner, server)
        cards = self.state["messages"]["team-information"][0]["embeds"]
        self.assertEqual(len(cards), 4)
        self.assertEqual(cards[1]["fields"][0]["value"], "• Synthetic Starter")
        self.assertIn("image", cards[-1])
        self.assertFalse(Planner(self.cfg, self.state).build_competitive_rosters()["actions"])

    def test_channel_copy_redacts_destinations_and_places_art(self):
        self.cfg["team_invites"] = {"overrivals": "https://example.invalid/overrivals",
                                    "valorant": "https://example.invalid/valorant"}
        server = FakeDiscord(self.state)
        self.run_once(server)
        rows = self.state["channels"]
        category = next(row for row in rows if row["name"] == "Community")
        games = next(row for row in rows if row["name"] == "Games")
        for index, key in enumerate(("overwatch", "deadlock", "marvel-rivals", "valorant", "smash",
                                     "variety-games")):
            rows.append({"id": str(900000000000000000 + index), "name": key, "type": 0,
                         "parent_id": games["id"]})
        rows.remove(next(row for row in rows if row["name"] == "art"))
        self.state["messages"].pop("art")
        planner = Planner(self.cfg, self.state)
        plan = planner.build_channel_copy()
        self.assertNotIn("example.invalid", json.dumps(plan))
        self.assertIn("@team-invite:valorant:", json.dumps(plan))
        with patch("src.builder.log"), patch("builtins.print"):
            execute(plan, planner, server)
        sorted_community = [row["name"] for row in sorted(rows, key=lambda row: row.get("position", 0))
                            if row.get("parent_id") == category["id"]]
        self.assertEqual(sorted_community[sorted_community.index("self-promo") - 1], "art")
        for key, names in (("overwatch", ("overrivals",)), ("marvel-rivals", ("overrivals",)),
                           ("valorant", ("valorant",)), ("deadlock", ())):
            buttons = self.state["messages"][key][0]["components"]
            self.assertEqual([button["url"] for row in buttons for button in row["components"]],
                             [self.cfg["team_invites"][name] for name in names])
        self.assertEqual([len(row["components"]) for row in self.state["messages"]["resources"][0]["components"]],
                         [2, 4])
        self.assertFalse(Planner(self.cfg, self.state).build_channel_copy()["actions"])

    def test_visual_polish_keeps_existing_picker_and_event_role_permissions(self):
        self.cfg["dolphin_id"] = "119912345678901234"
        server = FakeDiscord(self.state)
        self.run_once(server)
        event = next(row for row in self.state["channels"] if row["name"] == "event-announcements")
        staff = next(row for row in self.state["channels"] if row["name"] == "Staff Vc")
        self.state["channels"].remove(staff)
        original = deepcopy(event["permission_overwrites"])
        before = deepcopy(self.state["onboarding"])
        planner = Planner(self.cfg, self.state)
        plan = planner.build_visual_polish()
        self.assertEqual([action["method"] for action in plan["actions"]], ["POST", "PUT"])
        with patch("src.builder.log"), patch("builtins.print"):
            execute(plan, planner, server)
        self.assertEqual(event["permission_overwrites"][:-1], original)
        self.assertEqual(self.state["onboarding"], before)
        self.assertFalse(Planner(self.cfg, self.state).build_visual_polish()["actions"])

    def test_community_update_swaps_channel_names_with_original_join_id(self):
        server = FakeDiscord(self.state)
        self.run_once(server)
        by_name = {channel["name"]: channel for channel in self.state["channels"]}
        landing, chat = by_name["welcome"], by_name["general"]
        landing.update(name="general", parent_id=by_name["Community"]["id"])
        chat.update(name="welcome", parent_id=by_name["Start Here"]["id"])
        self.state["guild"]["system_channel_flags"] = 15
        optional = {"Overwatch 2", "VALORANT 2", "Marvel Rivals 2"}
        self.state["channels"] = [channel for channel in self.state["channels"] if channel["name"] not in optional]
        planner = Planner(self.cfg, self.state)
        plan = planner.build_community_update()
        self.assertEqual(plan["actions"][0]["body"]["name"], "welcome-channel-swap")
        with patch("src.builder.log"), patch("builtins.print"):
            execute(plan, planner, server)
        self.assertEqual(landing["id"], self.state["guild"]["system_channel_id"])
        self.assertEqual(self.state["guild"]["system_channel_flags"], 6)
        self.assertEqual((landing["name"], chat["name"]), ("welcome", "general"))
        for name in optional:
            room = next(channel for channel in self.state["channels"] if channel["name"] == name)
            self.assertTrue(any(entry["id"] == GUILD and int(entry["deny"]) & P["view"]
                                for entry in room["permission_overwrites"]))
        self.assertFalse(Planner(self.cfg, self.state).build_community_update()["actions"])

    def test_music_access_works_with_a_bot_installed_without_a_role(self):
        member_data = {"user": {"id": JOCKIE_MUSIC, "bot": True}, "roles": []}
        rest = Mock()
        rest.request.return_value = member_data
        self.assertTrue(jockie_installed(rest))
        rest.request.assert_called_once_with("GET", BASE + f"/members/{JOCKIE_MUSIC}")
        rest.request.side_effect = APIError("GET", BASE, 404, 10007)
        self.assertFalse(jockie_installed(rest))

        self.run_once(FakeDiscord(self.state))
        self.state["music_bot_installed"] = True
        planner = Planner(self.cfg, self.state)
        actions = planner.build_community_update()["actions"]
        room = {key: planner.channels[key] for key in ("music-voice", "valorant-practice")}
        for key, channel_id in room.items():
            action = next(a for a in actions if a["route"] == f"/channels/{channel_id}")
            permissions = next(p for p in action["body"]["permission_overwrites"] if p["id"] == JOCKIE_MUSIC)
            self.assertTrue(int(permissions["allow" if key == "music-voice" else "deny"]) & P["connect"])

    def test_emoji_update_keeps_live_choices_and_uploads_animation(self):
        server = FakeDiscord(self.state)
        self.run_once(server)
        names = {"game_overwatch", "game_valorant", "game_league", "game_minecraft", "game_smash",
                 "game_marvel_rivals", "game_deadlock", "game_fortnite"}
        self.state["emojis"] = [emoji for emoji in self.state["emojis"] if emoji["name"].startswith("dolphin_")]
        onboarding = self.state["onboarding"]
        custom_choices = []
        for prompt in onboarding["prompts"]:
            for option in prompt["options"]:
                if option["emoji"]["name"] in names:
                    option["emoji"] = {"id": None, "name": "🎮"}
                    custom_choices.append(option["id"])
        self.assertEqual(len(custom_choices), len(names))
        onboarding["prompts"][0]["options"][0]["description"] = "A description edited in Discord"
        before = {option["id"]: (option["description"], option["role_ids"], option["channel_ids"])
                  for prompt in onboarding["prompts"] for option in prompt["options"]}
        planner = Planner(self.cfg, self.state)
        plan = planner.build_emoji_update()
        self.assertEqual(len(plan["actions"]), 26)
        with patch("src.builder.log"), patch("builtins.print"):
            execute(plan, planner, server)
        options = [option for prompt in self.state["onboarding"]["prompts"] for option in prompt["options"]]
        self.assertEqual({option["id"]: (option["description"], option["role_ids"], option["channel_ids"])
                          for option in options}, before)
        self.assertEqual({option["emoji"]["name"] for option in options if option["id"] in custom_choices}, names)
        self.assertTrue(next(emoji["animated"] for emoji in self.state["emojis"] if emoji["name"] == "kirby_jam"))
        self.assertEqual(Planner(self.cfg, self.state).build_emoji_update()["actions"], [])

    def test_partial_execution_resumes_without_duplicates(self):
        server = FakeDiscord(self.state, interrupt=57)
        with self.assertRaisesRegex(RuntimeError, "interruption"):
            self.run_once(server)
        server.interrupt = None
        self.run_once(server)
        self.assertEqual(len({r["name"] for r in self.state["roles"]}), len(self.cfg["roles"]) + 1)
        self.assertEqual(len(self.state["messages"]), len(resources(self.cfg)))
        self.assertEqual(Planner(self.cfg, self.state).build(live=True)["actions"], [])

    def test_live_plan_changes_after_state_change(self):
        draft = Planner(self.cfg, self.state).build(live=True)
        self.state["guild"]["verification_level"] = 4
        self.assertNotEqual(draft["approval"], Planner(self.cfg, self.state).build(live=True)["approval"])

    def test_invite_filter_preserves_independent_rules_and_alerts_staff(self):
        self.state["rules"].append({"id": "777777777777777777", "name": "Existing keywords", "trigger_type": 1})
        plan = self.run_once(FakeDiscord(self.state))
        rule = next(action for action in plan["actions"] if "Discord invite ads" in action["label"])
        self.assertEqual(rule["method"], "POST")
        self.assertEqual(rule["body"]["trigger_metadata"]["regex_patterns"], [INVITE_PATTERN])
        self.assertEqual(rule["body"]["actions"][1]["metadata"]["channel_id"], "@channel:moderation-alerts")
        self.assertTrue(re.search(INVITE_PATTERN, "join HTTPS://DISCORD.GG/example"))
        self.assertTrue(re.search(INVITE_PATTERN, "https://discord.com/invite/example"))
        self.assertIsNone(re.search(INVITE_PATTERN, "https://discord.com/channels/123/456"))
        self.assertEqual(Planner(self.cfg, self.state).build(live=True)["actions"], [])

    def test_staff_forum_tags_and_access(self):
        self.run_once(FakeDiscord(self.state))
        forum = next(ch for ch in self.state["channels"] if ch["name"] == "staff-meetings")
        self.assertEqual([tag["name"] for tag in forum["available_tags"]],
                         ["Agenda", "Discussion", "Decisions", "Action Items"])
        self.assertIn({"id": GUILD, "type": 0, "allow": "0", "deny": str(P["view"])},
                      forum["permission_overwrites"])

    def test_builder_preserves_direct_streamcord_posting_access(self):
        server = FakeDiscord(self.state)
        self.run_once(server)
        self.state["roles"].append(server.make({"name": "Streamcord", "position": 1, "managed": True,
                                               "tags": {"bot_id": STREAMCORD}, "permissions": "0"}))
        socials = next(channel for channel in self.state["channels"] if channel["name"] == "socials")
        entry = {"id": STREAMCORD, "type": 1, "allow": str(STREAMCORD_POSTING), "deny": "0"}
        socials["permission_overwrites"].append(entry)
        self.assertFalse(Planner(self.cfg, self.state).build(live=True)["actions"])
        socials["permission_overwrites"].remove(entry)
        self.assertFalse(Planner(self.cfg, self.state).build(live=True)["actions"])

    def test_lounge_merge_preserves_both_channel_ids_and_archives_old_information(self):
        server = FakeDiscord(self.state)
        self.run_once(server)
        primary = next(ch for ch in self.state["channels"] if ch["name"] == "lounge-info")
        archived = next(ch for ch in self.state["channels"] if ch["name"] == "lounge-information-archive")
        primary_id, archived_id = primary["id"], archived["id"]
        primary["name"] = "lounge-updates"
        primary["parent_id"] = next(c["id"] for c in self.state["channels"] if c["name"] == "Announcements")
        archived["name"] = "lounge-information"
        archived["parent_id"] = next(c["id"] for c in self.state["channels"] if c["name"] == "Esports Lounge")
        legacy = Planner(self.cfg, self.state)
        actions = legacy.build(live=True)["actions"]
        self.assertEqual(legacy.channels["lounge-updates"], primary_id)
        self.assertEqual(legacy.channels["lounge-information"], archived_id)
        self.assertTrue(any(a["label"] == "Update announcement lounge-info" for a in actions))
        self.run_once(server)
        self.assertEqual(archived["name"], "lounge-information-archive")
        self.assertEqual(Planner(self.cfg, self.state).build(live=True)["actions"], [])


class SocialFeedTests(unittest.IsolatedAsyncioTestCase):
    async def test_instagram_seeds_once_and_resumes_after_send_fails(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "feed.json"
            old = instagram.Post(100, "1", "https://www.instagram.com/p/example-old/")
            new = instagram.Post(200, "2", "https://www.instagram.com/reel/example-new/")
            send = AsyncMock()
            await instagram.deliver([old], send, path)
            send.assert_not_awaited()
            send.side_effect = RuntimeError("not delivered")
            with self.assertRaises(RuntimeError):
                await instagram.deliver([old, new], send, path)
            self.assertEqual(read_json(path), [100, "1"])
            send.side_effect = None
            send.reset_mock()
            await instagram.deliver([old, new], send, path)
            await instagram.deliver([old, new], send, path)
            send.assert_awaited_once_with(new)

    async def test_instagram_posts_use_the_club_account_and_verified_urls(self):
        media = {"data": [{"id": "1", "permalink": "https://www.instagram.com/p/demo/",
                          "timestamp": "2026-12-16T12:00:00+00:00"},
                         {"id": "2", "permalink": "https://example.org/p/demo/"}]}
        with patch("src.instagram.get_graph", side_effect=[{"username": "esportscsuci", "user_id": "42"}, media]):
            posts = await instagram.fetch_posts("test")
        self.assertEqual([post.media_id for post in posts], ["1"])
        with patch("src.instagram.get_graph", return_value={"username": "other", "user_id": "42"}):
            with self.assertRaisesRegex(ValueError, "official"):
                await instagram.fetch_posts("test")

    async def test_instagram_unified_login_reads_only_the_official_club_feed(self):
        accounts = {"data": [{"id": "123", "username": "another-account"},
                             {"id": "456", "username": "EsportsCSUCI"}]}
        with patch("src.instagram.get_graph", side_effect=[accounts, {"data": []}]) as request:
            self.assertEqual(await instagram.fetch_posts("test", unified=True), [])
        first, second = request.await_args_list
        self.assertEqual(first.args[1], "me/assigned_instagram_accounts")
        self.assertEqual(second.args[1], "456/media")
        self.assertTrue(all(call.kwargs["graph"] == instagram.UNIFIED_GRAPH for call in (first, second)))


class TransportTests(unittest.TestCase):
    def mock_error(self, code, payload):
        return HTTPError("https://discord.com/api/v10/", code, "error", Message(),
                         io.BytesIO(json.dumps(payload).encode()))

    def test_dry_run_blocks_writes_and_redirect_rejected(self):
        opener = Mock()
        rest = Rest("fake", opener=opener)
        with self.assertRaisesRegex(RuntimeError, "Dry run"):
            rest.request("PATCH", "/target", {})
        with self.assertRaises(ValueError):
            rest.request("GET", "//other/path")
        opener.open.assert_not_called()

    def test_rate_limit_and_safe_retry(self):
        opener, sleep, response = Mock(), Mock(), Mock()
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock()
        response.read.return_value = b'{"ok":true}'
        opener.open.side_effect = [self.mock_error(429, {"retry_after": 1.25}),
                                   self.mock_error(502, {}), response]
        result = Rest("fake", opener=opener, sleep=sleep).request("GET", "/sample")
        self.assertEqual(result, {"ok": True})
        self.assertEqual([c.args[0] for c in sleep.call_args_list], [1.25, 2])

    def test_ambiguous_create_not_retried_and_no_server_error_body(self):
        opener = Mock()
        opener.open.side_effect = self.mock_error(502, {"message": "TOKEN_SENTINEL", "code": 3})
        with self.assertRaises(RuntimeError) as error:
            Rest("TOKEN_SENTINEL", writable=True, opener=opener).request("POST", "/sample", {})
        self.assertNotIn("TOKEN_SENTINEL", str(error.exception))
        self.assertEqual(opener.open.call_count, 1)

    def test_credential_launcher_contract(self):
        self.assertEqual(BUILDER_ID, BUILDER)
        self.assertEqual(TARGET.format("builder"), "CSUCI-Esports-2027/builder")
        self.assertFalse(TOKEN_PATTERN.fullmatch("Bot arbitrary token"))
        self.assertIn("-m src.credentials", (ROOT / "SETUP_CREDENTIALS.bat").read_text())
        self.assertIn("!.env.example", (ROOT / ".gitignore").read_text())
        self.assertNotIn("DISCORD_TOKEN=", (ROOT / ".env.example").read_text())


class LfgTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.now = 1800000000
        self.path = Path(self.temp.name) / "state.sqlite"
        self.store = ClubStore(self.path, clock=lambda: self.now)

    def group(self):
        return self.store.create(1, "Overwatch", "Quick Play", "Casual", "Open", 1, "now", "Warm up.")

    def test_join_leave_close_and_capacity(self):
        group = self.group()
        self.store.act(group, 2, "join")
        self.assertEqual(self.store.get(group)["players"], [2])
        self.assertIn("already", self.store.act(group, 2, "join"))
        with self.assertRaisesRegex(ValueError, "full"):
            self.store.act(group, 3, "join")
        self.store.act(group, 2, "leave")
        self.store.act(group, 3, "join")
        with self.assertRaisesRegex(ValueError, "host"):
            self.store.act(group, 3, "close")
        self.store.act(group, 1, "close")
        self.assertTrue(self.store.get(group)["inactive"])

    def test_restart_and_expiry(self):
        group = self.group()
        self.store.bind(group, 10)
        retry = ClubStore(self.path, clock=lambda: self.now)
        self.assertEqual(retry.active_message_ids(), [(group, 10)])
        self.now += 10801
        self.assertEqual(retry.expired_posts(), [(group, 10)])
        self.assertTrue(retry.get(group)["inactive"])
        with self.assertRaisesRegex(ValueError, "closed"):
            retry.act(group, 2, "join")

    def test_atomic_notification_cooldowns(self):
        self.assertEqual(self.store.cooldown(("game", 1800), ("user", 3600)), 0)
        self.assertEqual(self.store.cooldown(("fresh", 10), ("user", 3600)), 3600)
        self.assertEqual(self.store.cooldown(("fresh", 10)), 0)
        self.now += 1800
        self.assertEqual(self.store.cooldown(("game", 1800)), 0)

    def test_input_validation_and_public_clip_allowlist(self):
        with self.assertRaises(ValueError):
            cleaned("@everyone", 60)
        with self.assertRaises(ValueError):
            cleaned("https://example.org/", 60)
        with self.assertRaises(ValueError):
            start_time("2027-01-01T07:00", self.now)
        with self.assertRaises(ValueError):
            public_clip("https://youtube.com@bad.example/video")
        self.assertEqual(public_clip("https://youtu.be/abc"), "https://youtu.be/abc")

    def test_slash_catalog_schema_buttons_and_gateway_intents(self):
        async def check():
            cfg = read_json(ROOT / "config/dolphin.json")
            with patch("src.dolphin.ClubStore", return_value=self.store):
                bot = Dolphin(cfg, {}, {}, "123456789012345678")
            self.assertEqual({c.name for c in bot.tree.get_commands(guild=discord.Object(id=int(GUILD)))},
                             set(COMMANDS))
            self.assertTrue({"lfg", "duo", "kudos"}.isdisjoint(COMMANDS))
            self.assertFalse(bot.intents.members or bot.intents.message_content or bot.intents.presences)
            self.assertTrue(bot.intents.guild_reactions and bot.intents.dm_messages)
            trivia = TriviaView(1, cfg["trivia"][0])
            self.assertEqual(len(trivia.children[0].options), 3)
            await bot.close()
        asyncio.run(check())

    def test_dolphin_setup_invite_and_token_checks(self):
        application = "1189123456789012345"
        link = urlsplit(install_url(application))
        self.assertEqual((link.scheme, link.netloc, link.path),
                         ("https", "discord.com", "/oauth2/authorize"))
        params = {key: values[0] for key, values in parse_qs(link.query).items()}
        self.assertEqual(params, {"client_id": application, "integration_type": "0",
                                  "scope": "bot applications.commands", "permissions": "0",
                                  "guild_id": GUILD, "disable_guild_select": "true"})
        for invalid in (BUILDER, "not-an-id"):
            with self.assertRaises(ValueError):
                install_url(invalid)

        rest = Mock()
        rest.request.side_effect = [{"bot": True, "id": application}, {"id": GUILD}]
        check_install(rest, application)
        self.assertEqual([call.args for call in rest.request.call_args_list],
                         [("GET", "/users/@me"), ("GET", f"/guilds/{GUILD}")])
        rest.request.side_effect = [{"bot": True, "id": BUILDER}]
        with self.assertRaisesRegex(RuntimeError, "different app"):
            check_install(rest, application)
        rest.request.side_effect = [{"bot": True, "id": application},
                                    APIError("GET", f"/guilds/{GUILD}", 403)]
        with self.assertRaisesRegex(RuntimeError, "complete Authorize"):
            check_install(rest, application)

    def test_personal_game_choices_and_private_help(self):
        async def check():
            cfg = read_json(ROOT / "config/dolphin.json")
            guild = discord.Object(id=int(GUILD))
            channels = {"pick-your-roles": 123, "event-announcements": 456}
            with patch("src.dolphin.ClubStore", return_value=self.store):
                bot = Dolphin(cfg, channels, {"game-fortnite": 77}, "123456789012345678")
            send = AsyncMock()
            member = SimpleNamespace(display_name="@everyone", roles=[SimpleNamespace(id=77)])
            interaction = SimpleNamespace(user=member, guild_id=guild.id,
                                          response=SimpleNamespace(send_message=send))
            try:
                command = bot.tree.get_command("meta", guild=guild)
                parameter = next(p for p in command.parameters if p.name == "game")
                self.assertTrue(parameter.autocomplete)
                autocomplete = command._params["game"].autocomplete
                choices = await autocomplete(interaction, "")
                self.assertEqual(choices[0].value, "Fortnite")
                self.assertEqual(len(choices), len(bot.cfg["games"]))
                query = await autocomplete(interaction, "over")
                self.assertEqual([choice.value for choice in query], ["Overwatch"])
                help_command = bot.tree.get_command("help", guild=guild)
                await help_command.callback(interaction)
                self.assertTrue(send.call_args.kwargs["ephemeral"])
                welcome = send.call_args.kwargs["embed"]
                self.assertIn("Fortnite", welcome.description)
                self.assertNotIn("@everyone", welcome.title)
                random_pick = bot.tree.get_command("randomgame", guild=guild)
                await random_pick.callback(interaction, my_games=True)
                self.assertEqual(send.call_args.kwargs["embed"].title, "Fortnite")
                self.assertEqual(send.call_args.kwargs["embed"].image.url, "attachment://game-fortnite.png")
                self.assertEqual(send.call_args.kwargs["file"].filename, "game-fortnite.png")
                with self.assertRaisesRegex(ValueError, "Choose a game"):
                    await command.callback(interaction, game="unknown")
            finally:
                await bot.close()
        asyncio.run(check())


    def test_help_keeps_the_delivered_reply_if_discord_callback_decoding_fails(self):
        async def check():
            cfg = read_json(ROOT / "config/dolphin.json")
            guild = discord.Object(id=int(GUILD))
            channels = {"pick-your-roles": 123, "event-announcements": 456}
            with patch("src.dolphin.ClubStore", return_value=self.store):
                bot = Dolphin(cfg, channels, {}, "123456789012345678")
            send = AsyncMock(side_effect=AttributeError("reply data could not be decoded"))
            response = SimpleNamespace(send_message=send, is_done=Mock(return_value=True))
            member = SimpleNamespace(display_name="Member", roles=[])
            interaction = SimpleNamespace(user=member, guild_id=guild.id, response=response)
            help_command = bot.tree.get_command("help", guild=guild)
            try:
                with self.assertLogs("dolphin", level="WARNING") as logs:
                    await help_command.callback(interaction)
                send.assert_awaited_once()
                self.assertIn("Discord delivered the reply", logs.output[0])
                response.is_done.return_value = False
                with self.assertRaises(AttributeError):
                    await help_command.callback(interaction)
            finally:
                await bot.close()
        asyncio.run(check())


class MarkupCollector(HTMLParser):
    def __init__(self):
        super().__init__()
        self.targets = []
        self.alts = []

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        for key in ("href", "src"):
            if key in data:
                self.targets.append(data[key])
        if tag == "img":
            self.alts.append("alt" in data)


class TicketTests(unittest.IsolatedAsyncioTestCase):
    async def test_private_ticket_is_reused_and_only_requester_or_staff_can_close(self):
        async def history(*args, **kwargs):
            yield SimpleNamespace(author=SimpleNamespace(id=300), content=INTRO)

        with tempfile.TemporaryDirectory() as folder:
            store = ClubStore(Path(folder) / "test.sqlite3")
            member = SimpleNamespace(id=20)
            bot = SimpleNamespace(store=store, user=SimpleNamespace(id=300), role_ids={"esports-staff": 80},
                                  channel_ids={"get-help": 30}, fetch_channel=AsyncMock())
            guild = SimpleNamespace(id=int(GUILD), active_threads=AsyncMock(return_value=[]))
            thread = Mock(spec=discord.Thread, id=40, parent_id=30, owner_id=300, guild=guild,
                          archived=False, locked=False, history=history, add_user=AsyncMock(), edit=AsyncMock())
            thread.name = ticket_name(member.id)
            thread.is_private.return_value = True
            parent = SimpleNamespace(create_thread=AsyncMock(return_value=thread))
            request = SimpleNamespace(user=member, guild=guild, channel=parent)
            self.assertEqual(await TicketDesk(bot).get_or_open(request), thread)
            self.assertEqual(parent.create_thread.call_args.kwargs["type"], discord.ChannelType.private_thread)
            self.assertFalse(parent.create_thread.call_args.kwargs["invitable"])
            self.assertEqual(store.ticket(member.id), thread.id)
            bot.fetch_channel.return_value = thread
            desk = TicketDesk(bot)
            self.assertEqual(await desk.get_or_open(request), thread)
            self.assertEqual(parent.create_thread.await_count, 1)
            other = Mock(spec=discord.Member, id=21, roles=[], guild_permissions=discord.Permissions.none())
            event = SimpleNamespace(guild_id=int(GUILD), channel=thread, user=other)
            self.assertFalse(desk.can_close(event))
            other.roles.append(SimpleNamespace(id=80))
            self.assertTrue(desk.can_close(event))
            request.guild_id = int(GUILD)
            request.channel = thread
            request.channel_id = thread.id
            request.response = SimpleNamespace(defer=AsyncMock())
            request.followup = SimpleNamespace(send=AsyncMock())
            await desk.close(request)
            self.assertTrue(thread.edit.call_args.kwargs["locked"])
            self.assertTrue(thread.edit.call_args.kwargs["archived"])
            self.assertIsNone(store.ticket(member.id))


class RolePickerTests(unittest.IsolatedAsyncioTestCase):
    def test_options_cover_game_alert_and_volunteer_interests_without_protected_roles(self):
        cfg = load_config()
        choices = [entry for _, _, options in panel_options(cfg) for entry in options]
        expected = {r["key"] for r in cfg["roles"] if r["kind"] in ("game", "notification", "volunteer")}
        self.assertEqual({key for _, key, _, _, _ in choices}, expected)
        game = {"id": "1", "position": 1, "permissions": "0"}
        service = {"id": "2", "position": 2, "permissions": str(P["roles"])}
        managed = {"id": "3", "position": 1, "permissions": "0", "managed": True}
        self.assertTrue(picker_scope_is_safe([game, service, managed], "2", ["1"]))
        self.assertFalse(picker_scope_is_safe([game, service, dict(managed, managed=False)], "2", ["1"]))

    async def test_only_picker_reactions_can_grant_or_remove_opt_in_roles(self):
        class RankedRole(SimpleNamespace):
            def __ge__(self, other):
                return self.position >= other.position

        role = RankedRole(name="Game · Overwatch", managed=False, position=1, permissions=SimpleNamespace(value=0))
        member = SimpleNamespace(bot=False, pending=False, add_roles=AsyncMock(), remove_roles=AsyncMock())
        guild = SimpleNamespace(get_role=Mock(return_value=role), fetch_member=AsyncMock(return_value=member),
                                me=SimpleNamespace(top_role=SimpleNamespace(position=2),
                                                   guild_permissions=SimpleNamespace(manage_roles=True)))
        bot = SimpleNamespace(user=SimpleNamespace(id=99), channel_ids={"pick-your-roles": 10},
                              role_ids={"game-overwatch": 200}, get_guild=Mock(return_value=guild))
        picker = RolePicker(bot)
        picker.messages = {20: {"🎮": ("🎮", "game-overwatch", role.name)}}
        event = dict(guild_id=int(GUILD), channel_id=10, message_id=20, user_id=1, emoji="🎮", member=member)
        await picker.react(SimpleNamespace(**dict(event, message_id=21)), adding=True)
        member.add_roles.assert_not_awaited()
        await picker.react(SimpleNamespace(**event), adding=True)
        member.add_roles.assert_awaited_once()
        await picker.react(SimpleNamespace(**event), adding=False)
        member.remove_roles.assert_awaited_once()
        role.permissions.value = P["roles"]
        await picker.react(SimpleNamespace(**event), adding=True)
        self.assertEqual(member.add_roles.await_count, 1)


class ArtifactTests(unittest.TestCase):
    def test_game_card_attachments(self):
        cfg = load_config()
        colors = {role["key"]: role["color"] for role in cfg["roles"]}
        self.assertEqual(len({colors[game["role"]] for game in cfg["games"]}), 13)
        keys = [game["role"] for game in cfg["games"]] + ["team-servers", "team-games"]
        for key in keys:
            file = ROOT / "graphics/export" / f"{key}.png"
            with self.subTest(key=key), Image.open(file) as graphic:
                self.assertEqual(graphic.size, (960, 480))
                self.assertLess(file.stat().st_size, 1024 * 1024)

    def test_supplied_server_emoji_upload_dimensions(self):
        paths = [path for path in (ROOT / "emojis").iterdir() if not path.name.startswith("dolphin_")]
        self.assertEqual(len(paths), 25)
        for path in paths:
            with self.subTest(path=path.name), Image.open(path) as image:
                self.assertEqual(image.size, (128, 128))
                self.assertLessEqual(path.stat().st_size, 256 * 1024)
                self.assertEqual(image.is_animated, path.suffix == ".gif")
                self.assertEqual(image.convert("RGBA").getchannel("A").getextrema()[0], 0)

    def test_graphic_exports_dimensions_caps_and_readability(self):
        spec = read_json(ROOT / "config/graphics.json")
        for key, *_ in spec["cards"]:
            with Image.open(ROOT / "graphics/export" / f"{key}.png") as art:
                self.assertEqual(art.size, (1280,640))
                light, bright = art.resize((320,160)).convert("L").getextrema()
                self.assertGreater(bright - light, 135)
        for folder, dims, limit, names in (("emojis", (128,128), 256*1024, spec["emotions"]),
                                          ("stickers", (320,320), 512*1024, spec["stickers"])):
            for emotion in names:
                path = ROOT / folder / f"dolphin_{emotion}.png"
                self.assertLessEqual(path.stat().st_size, limit)
                with Image.open(path) as art:
                    self.assertEqual(art.size, dims)
                    self.assertEqual(art.getchannel("A").getextrema(), (0,255))
        with Image.open(ROOT / "graphics/export/spring-2027-qr.png") as poster:
            self.assertEqual(poster.size, (1080,1350))
        with Image.open(ROOT / "graphics/export/dolphin-app-icon.png") as icon:
            self.assertEqual(icon.size, (1024, 1024))
            self.assertEqual(icon.format, "PNG")

    def test_dashboard_local_links_and_responsive_contract(self):
        for folder in ("preview", "link-hub"):
            with self.subTest(folder=folder):
                path = ROOT / folder / "index.html"
                source = path.read_text(encoding="utf-8")
                self.assertIn("width=device-width", source)
                self.assertIn('lang="en"', source)
                self.assertIn('<main', source)
                if folder == "link-hub":
                    self.assertIn(load_config()["links"]["club"], source)
                self.assertNotIn("find your way", source.lower())
                parser = MarkupCollector()
                parser.feed(source)
                self.assertTrue(all(parser.alts))
                for target in parser.targets:
                    url = urlsplit(target)
                    if not url.scheme and url.path:
                        self.assertTrue((path.parent / unquote(url.path)).exists(), target)
                    elif url.scheme:
                        self.assertEqual(url.scheme, "https")
                style = (path.parent / "style.css").read_text(encoding="utf-8")
                self.assertIn("@media(max-width:660px)", style)
                for asset in re.findall(r'url\("([^"]+)"\)', style):
                    self.assertTrue((path.parent / asset).is_file(), asset)

    def test_core_offline_functions_have_native_channels(self):
        cfg = load_config()
        channels = channel_map(cfg)
        for key in ("pick-your-roles", "general-hangout", "game-forum", "suggestions",
                    "community-polls", "report-a-problem", "join-the-club", "event-announcements"):
            self.assertIn(key, channels)
        invite = cfg["links"]["stagingInvite"]
        if invite is not None:
            self.assertRegex(invite, r"^https://discord\.gg/[A-Za-z0-9-]+$")
            self.assertNotEqual(invite, cfg["links"]["legacyDiscord"])


if __name__ == "__main__":
    unittest.main()
