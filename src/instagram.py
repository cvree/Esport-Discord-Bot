"""Read the club's own public Instagram permalink feed through Meta's official API."""

import asyncio
from datetime import UTC, datetime
from getpass import GetPassWarning
import re
import sys
from typing import NamedTuple

import aiohttp

from src.credentials import prompt_token, save_token
from src.model import ROOT, read_json, save_json

GRAPH = "https://graph.instagram.com/v27.0"
UNIFIED_GRAPH = "https://graph.facebook.com/v27.0"
CLUB_ACCOUNT = "esportscsuci"
STATE = ROOT / ".local/instagram-feed.json"
PERMALINK = re.compile(r"https://(?:www\.)?instagram\.com/(?:p|reel|tv)/[A-Za-z0-9_-]+/?")
MEDIA_ID = re.compile(r"[0-9]{1,24}")


class Post(NamedTuple):
    published_at: int
    media_id: str
    url: str


async def get_graph(client, path, *, graph=GRAPH, **params):
    async with client.get(f"{graph}/{path}", params=params, allow_redirects=False) as response:
        if response.status != 200:
            raise ValueError(f"Instagram returned HTTP {response.status}. Check the club access token.")
        return await response.json()


async def fetch_posts(token, *, unified=False):
    graph = UNIFIED_GRAPH if unified else GRAPH
    try:
        async with aiohttp.ClientSession(headers={"Authorization": f"Bearer {token}"},
                                        timeout=aiohttp.ClientTimeout(total=20)) as client:
            if unified:
                accounts = await get_graph(client, "me/assigned_instagram_accounts", graph=graph,
                                           fields="id,username", limit=100)
                account = next((item for item in accounts["data"]
                                if item.get("username", "").casefold() == CLUB_ACCOUNT), {})
                user_id = str(account.get("id", ""))
            else:
                account = await get_graph(client, "me", graph=graph, fields="user_id,username")
                user_id = str(account.get("user_id", ""))
            if account.get("username", "").casefold() != CLUB_ACCOUNT or not MEDIA_ID.fullmatch(user_id):
                raise ValueError(f"Authorize the official @{CLUB_ACCOUNT} professional account.")
            batch = await get_graph(client, f"{user_id}/media", graph=graph, fields="id,permalink,timestamp", limit=50)
        posts = []
        for entry in batch["data"]:
            media_id, url = str(entry["id"]), entry.get("permalink") or ""
            if MEDIA_ID.fullmatch(media_id) and PERMALINK.fullmatch(url):
                stamp = datetime.fromisoformat(entry["timestamp"])
                if stamp.tzinfo is not None:
                    posts.append(Post(int(stamp.timestamp()), media_id, url))
        return sorted(posts)
    except (aiohttp.ClientError, TimeoutError, KeyError, TypeError, AttributeError):
        raise ValueError("Could not read the Instagram feed. Check the club access token and connection.") from None


async def deliver(posts, send, path=STATE):
    if not path.is_file():
        # The first successful check remembers the newest post and sends nothing.
        newest = max(posts, default=Post(int(datetime.now(UTC).timestamp()), "", ""))
        save_json(path, newest[:2])
        return
    marker = tuple(read_json(path))
    for post in posts:
        if post[:2] > marker:
            await send(post)
            marker = post[:2]
            save_json(path, marker)


if __name__ == "__main__":
    try:
        credential = prompt_token("instagram-unified")
        asyncio.run(fetch_posts(credential, unified=True))
        save_token("instagram-unified", credential)
        print(f"Connected to @{CLUB_ACCOUNT}. DOLPHIN can post new Instagram links in #socials.")
    except (RuntimeError, ValueError, GetPassWarning, EOFError, KeyboardInterrupt) as error:
        print(str(error) or "Instagram setup canceled.", file=sys.stderr)
        raise SystemExit(1) from None
