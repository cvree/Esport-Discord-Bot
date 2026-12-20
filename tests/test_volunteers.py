import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

from src.lfg import ClubStore
from src.model import GUILD
from src.volunteers import ALERTS, INTERESTS, PICKER, VolunteerPrompts


class VolunteerTests(unittest.IsolatedAsyncioTestCase):
    async def test_only_an_explicit_reply_is_sent_once_to_the_officers(self):
        with tempfile.TemporaryDirectory() as temporary:
            store = ClubStore(Path(temporary) / "community.sqlite3")
            officer_channel = SimpleNamespace(send=AsyncMock())
            member = SimpleNamespace(id=9, bot=False, pending=False,
                                     send=AsyncMock(return_value=SimpleNamespace(id=17)))
            guild = SimpleNamespace(fetch_member=AsyncMock(return_value=member))
            bot = SimpleNamespace(store=store, get_guild=lambda _: guild,
                                  channel_ids={ALERTS: 20, PICKER: 21},
                                  role_ids=dict(zip(INTERESTS, range(100, 106))))
            view = VolunteerPrompts(bot)
            view.officer_channel = AsyncMock(return_value=officer_channel)
            interaction = SimpleNamespace(channel_id=21, guild_id=int(GUILD), user=member,
                                          response=SimpleNamespace(defer=AsyncMock()),
                                          followup=SimpleNamespace(send=AsyncMock()))
            await view.prompt(interaction, "officer")
            member.send.assert_awaited_once()
            self.assertIn("shares that message with CSUCI Esports officers",
                          member.send.call_args.args[0])
            reply = SimpleNamespace(id=18, author=member, guild=None, attachments=[],
                                    channel=SimpleNamespace(send=AsyncMock()), content="I can help on Fridays.")
            reply.reference = SimpleNamespace(message_id=16)
            await view.receive(reply)
            officer_channel.send.assert_not_called()
            reply.reference.message_id = 17
            await view.receive(reply)
            await view.receive(reply)
            officer_channel.send.assert_awaited_once()
            notice = officer_channel.send.call_args.kwargs
            self.assertIn(reply.content, notice["embed"].description)
            self.assertFalse(notice["allowed_mentions"].users)
            self.assertEqual(notice["nonce"], "18")
            reply.channel.send.assert_awaited_once()

    async def test_alert_state_is_disabled_without_verified_roles(self):
        bot = SimpleNamespace(channel_ids={ALERTS: 20}, role_ids={})
        self.assertFalse(VolunteerPrompts(bot).enabled)
