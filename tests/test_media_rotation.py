from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace as NS
import unittest
from unittest.mock import AsyncMock, Mock

import discord

from src.lfg import ClubStore
from src.media_rotation import CHANNEL, JOIN, MediaRotation
from src.model import GUILD


class RotationTests(unittest.IsolatedAsyncioTestCase):
    async def test_signup_turn_withdrawal_retry_restart_and_stop(self):
        with TemporaryDirectory() as temp:
            now = [1000]
            store = ClubStore(Path(temp) / "club.sqlite3", clock=lambda: now[0])
            guild = NS(id=int(GUILD), owner_id=1)
            people = {i: NS(id=i, bot=False, guild=guild, roles=[NS(id=9)] if i < 5 else [])
                      for i in (2, 3, 4, 5)}
            guild.fetch_member = AsyncMock(side_effect=lambda uid: people[uid])
            enrolled = [2, 3, 5]

            async def users(type):
                self.assertEqual(type, discord.ReactionType.normal)
                for uid in enrolled:
                    yield people[uid]

            post = NS(id=12, author=NS(id=90), content="", jump_url="signup", add_reaction=AsyncMock(),
                      edit=AsyncMock(), delete=AsyncMock(), reactions=[NS(emoji=JOIN, users=users)])
            channel = NS(guild=guild, get_partial_message=Mock(return_value=post),
                         send=AsyncMock(return_value=post), fetch_message=AsyncMock(return_value=post),
                         permissions_for=lambda member: NS(view_channel=True))
            bot = NS(store=store, role_ids={"content-manager": 9}, channel_ids={CHANNEL: 11}, user=post.author)
            interaction = NS(user=people[2], guild_id=int(GUILD), channel_id=11,
                             response=NS(defer=AsyncMock()), followup=NS(send=AsyncMock()))
            rotation = MediaRotation(bot)
            rotation.channel = AsyncMock(return_value=channel)
            await rotation.manage(interaction, "start", 2)
            post.add_reaction.assert_awaited_once_with(JOIN)
            await rotation.manage(interaction, "start", 2)
            channel.send.assert_awaited_once()
            await rotation.refresh()
            self.assertEqual(rotation.active()["current"], 2)
            self.assertEqual(rotation.active()["queue"], "[3]")
            self.assertEqual(channel.send.call_args.kwargs["allowed_mentions"].to_dict()["users"], [2])
            enrolled.append(4)
            await rotation.refresh()
            self.assertEqual(channel.send.await_count, 2)
            self.assertEqual(rotation.active()["queue"], "[3, 4]")
            now[0] += 2 * 86400
            channel.send.side_effect = OSError("offline")
            with self.assertRaises(OSError):
                await rotation.refresh()
            nonce = channel.send.call_args.kwargs["nonce"]
            rotation = MediaRotation(bot)
            rotation.channel = AsyncMock(return_value=channel)
            channel.send.side_effect = None
            await rotation.refresh()
            self.assertEqual(channel.send.call_args.kwargs["nonce"], nonce)
            self.assertEqual(rotation.active()["current"], 3)
            self.assertEqual(rotation.active()["queue"], "[4, 2]")
            enrolled.remove(3)
            await rotation.refresh()
            self.assertEqual(rotation.active()["current"], 4)
            interaction.user = people[5]
            with self.assertRaises(ValueError):
                await rotation.manage(interaction, "stop", 2)
            interaction.user = people[2]
            await rotation.manage(interaction, "stop", 2)
            post.delete.assert_awaited_once()
            self.assertIsNone(rotation.active())
