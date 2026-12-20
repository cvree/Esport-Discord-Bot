import asyncio
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

import discord

from src import rsvp
from src.lfg import ClubStore


class RSVPTests(unittest.TestCase):
    def test_explicit_offset_and_reminders_for_current_reactions_only(self):
        with self.assertRaisesRegex(ValueError, "UTC offset"):
            rsvp.event_timestamp("2027-02-01T19:30", 1801500000)

        async def check(store):
            goer = SimpleNamespace(id=4, bot=False, send=AsyncMock())
            late = SimpleNamespace(id=5, bot=False, send=AsyncMock())
            bot_account = SimpleNamespace(id=8, bot=True, send=AsyncMock())
            attendees = [goer, bot_account]
            async def users(type):
                self.assertIs(type, discord.ReactionType.normal)
                for user in attendees:
                    yield user
            post = SimpleNamespace(id=17, author=SimpleNamespace(id=8),
                                   reactions=[SimpleNamespace(emoji=rsvp.CHECK, users=users)],
                                   jump_url="https://discord.com/channels/1/2/17")
            channel = SimpleNamespace(name=rsvp.CHANNEL, fetch_message=AsyncMock(return_value=post))
            bot = SimpleNamespace(user=bot_account, store=store, mapped_channel=AsyncMock(return_value=channel))
            with patch.object(rsvp.discord, "TextChannel", SimpleNamespace):
                await rsvp.send_due(bot)
                channel.fetch_message.assert_not_awaited()
                now[0] += 1
                await rsvp.send_due(bot)
                self.assertIn("about one hour", goer.send.call_args.args[0])
                attendees[:] = [late, goer, bot_account]
                now[0] += 120
                await rsvp.send_due(bot)
                goer.send.assert_awaited_once()
                self.assertIn(":R>", late.send.call_args.args[0])
                bot_account.send.assert_not_awaited()
                now[0] = starts
                await rsvp.send_due(bot)
            with store.connect() as db:
                self.assertEqual(db.execute("SELECT COUNT(*) FROM rsvp_reminders").fetchone()[0], 0)

        now = [1801500000]
        starts = now[0] + 3601
        with TemporaryDirectory() as directory:
            store = ClubStore(Path(directory) / "community.sqlite3", clock=lambda: now[0])
            with store.connect() as db:
                db.execute("INSERT INTO rsvp_events VALUES (?, ?, ?)", (17, "Open play", starts))
            asyncio.run(check(store))
