"""Small transactional LFG store. Expired records are purged after a day."""

from datetime import datetime, timedelta, UTC
from pathlib import Path
import re
import sqlite3
import time


def cleaned(text, limit, *, required=False):
    text = " ".join((text or "").split())
    if (required and not text) or len(text) > limit:
        raise ValueError(f"Enter up to {limit} characters.")
    if re.search(r"<[!@#]|@(?:everyone|here)\b|https?://", text, flags=re.I):
        raise ValueError("Leave mentions and links out of this field.")
    return text


def start_time(text, now):
    if text.strip().lower() == "now":
        return int(now)
    try:
        dt = datetime.fromisoformat(text.strip())
        if dt.tzinfo is None:
            raise ValueError
        result = int(dt.timestamp())
        if result < now - 60 or result > now + 7 * 86400:
            raise ValueError
        return result
    except (ValueError, OverflowError):
        raise ValueError("Enter now or a time with UTC offset, for example 2027-02-01T19:30-08:00.") from None


class ClubStore:
    def __init__(self, path, *, clock=time.time):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.clock = clock
        with self.connect() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS groups (
                    id INTEGER PRIMARY KEY AUTOINCREMENT, owner INTEGER NOT NULL,
                    game TEXT NOT NULL, mode TEXT NOT NULL, pace TEXT NOT NULL, rank TEXT,
                    slots INTEGER NOT NULL CHECK(slots BETWEEN 1 AND 9), start_at INTEGER NOT NULL,
                    expires INTEGER NOT NULL, description TEXT, message INTEGER UNIQUE,
                    closed INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS participants (
                    group_id INTEGER NOT NULL REFERENCES groups(id) ON DELETE CASCADE,
                    member INTEGER NOT NULL, PRIMARY KEY (group_id, member)
                );
                CREATE TABLE IF NOT EXISTS cooldowns (
                    key TEXT PRIMARY KEY, until INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS voice_rooms (
                    channel INTEGER PRIMARY KEY
                );
                CREATE TABLE IF NOT EXISTS volunteer_prompts (
                    member INTEGER PRIMARY KEY, prompt INTEGER NOT NULL UNIQUE,
                    kind TEXT NOT NULL, expires INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS media_rotation (
                    id INTEGER PRIMARY KEY CHECK(id=1), message INTEGER NOT NULL UNIQUE,
                    days INTEGER NOT NULL CHECK(days BETWEEN 1 AND 30), queue TEXT NOT NULL DEFAULT '[]',
                    current INTEGER, due INTEGER NOT NULL DEFAULT 0, pending INTEGER NOT NULL DEFAULT 0,
                    revision INTEGER NOT NULL DEFAULT 0
                );
                CREATE TABLE IF NOT EXISTS rsvp_events (
                    message INTEGER PRIMARY KEY, title TEXT NOT NULL, starts INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS rsvp_reminders (
                    message INTEGER NOT NULL REFERENCES rsvp_events(message) ON DELETE CASCADE,
                    member INTEGER NOT NULL, PRIMARY KEY (message, member)
                );
                CREATE TABLE IF NOT EXISTS support_tickets (
                    requester INTEGER PRIMARY KEY, thread INTEGER NOT NULL UNIQUE
                );
            """)

    def connect(self):
        class Connection(sqlite3.Connection):
            def __exit__(self, *args):
                try:
                    return super().__exit__(*args)
                finally:
                    self.close()
        db = sqlite3.connect(self.path, timeout=5, factory=Connection)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        return db

    def cooldown(self, *entries):
        now = int(self.clock())
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            for key, seconds in entries:
                row = db.execute("SELECT until FROM cooldowns WHERE key=?", (key,)).fetchone()
                if row and row["until"] > now:
                    return row["until"] - now
            db.executemany("INSERT OR REPLACE INTO cooldowns VALUES (?,?)",
                           [(key, now + seconds) for key, seconds in entries])
            return 0

    def ticket(self, requester):
        with self.connect() as db:
            row = db.execute("SELECT thread FROM support_tickets WHERE requester=?", (requester,)).fetchone()
            return row["thread"] if row else None

    def remember_ticket(self, requester, thread):
        with self.connect() as db:
            db.execute("INSERT OR REPLACE INTO support_tickets VALUES (?,?)", (requester, thread))

    def forget_ticket(self, thread):
        with self.connect() as db:
            db.execute("DELETE FROM support_tickets WHERE thread=?", (thread,))

    def create(self, owner, game, mode, pace, rank, slots, when, description):
        now = int(self.clock())
        start = start_time(when, now)
        if pace not in {"Casual", "Competitive"} or not 1 <= slots <= 9:
            raise ValueError("Choose Casual or Competitive and request 1–9 players.")
        data = (owner, cleaned(game, 60, required=True), cleaned(mode, 40, required=True),
                pace, cleaned(rank, 40), slots, start, start + int(timedelta(hours=3).total_seconds()),
                cleaned(description, 240))
        with self.connect() as db:
            cur = db.execute("""INSERT INTO groups
                (owner,game,mode,pace,rank,slots,start_at,expires,description) VALUES (?,?,?,?,?,?,?,?,?)""", data)
            return cur.lastrowid

    def bind(self, group, message):
        with self.connect() as db:
            db.execute("UPDATE groups SET message=? WHERE id=?", (message, group))

    def discard(self, group):
        with self.connect() as db:
            db.execute("DELETE FROM groups WHERE id=? AND message IS NULL", (group,))

    def get(self, group):
        with self.connect() as db:
            row = db.execute("SELECT * FROM groups WHERE id=?", (group,)).fetchone()
            if not row:
                return None
            roster = db.execute("SELECT member FROM participants WHERE group_id=? ORDER BY rowid", (group,))
            return dict(row) | {"players": [r[0] for r in roster],
                                "inactive": bool(row["closed"]) or row["expires"] <= self.clock()}

    def act(self, group, user, action):
        with self.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT * FROM groups WHERE id=?", (group,)).fetchone()
            if not row or row["closed"] or row["expires"] <= self.clock():
                raise ValueError("That lobby has closed.")
            if action == "close":
                if user != row["owner"]:
                    raise ValueError("Only the host can close the lobby.")
                db.execute("UPDATE groups SET closed=1 WHERE id=?", (group,))
                return "Lobby closed."
            if user == row["owner"]:
                raise ValueError("The host is already part of the lobby.")
            member = db.execute("SELECT 1 FROM participants WHERE group_id=? AND member=?",
                                (group, user)).fetchone()
            if action == "leave":
                if not member:
                    return "You weren’t in the lobby."
                db.execute("DELETE FROM participants WHERE group_id=? AND member=?", (group, user))
                return "You left the lobby."
            if action != "join":
                raise ValueError("Unknown lobby action.")
            if member:
                return "You’re already in the lobby."
            current = db.execute("SELECT count(*) FROM participants WHERE group_id=?", (group,)).fetchone()[0]
            if current >= row["slots"]:
                raise ValueError("That lobby is full.")
            db.execute("INSERT INTO participants VALUES (?,?)", (group, user))
            return "You joined the lobby."

    def active_message_ids(self):
        with self.connect() as db:
            return [(r["id"], r["message"]) for r in db.execute(
                "SELECT id,message FROM groups WHERE message IS NOT NULL AND NOT closed AND expires>?",
                (self.clock(),))]

    def expired_posts(self):
        now = self.clock()
        with self.connect() as db:
            db.execute("DELETE FROM cooldowns WHERE until<=?", (now,))
            db.execute("DELETE FROM groups WHERE expires<? OR (message IS NULL AND start_at<?)",
                       (now - 86400, now - 3600))
            return [(r["id"], r["message"]) for r in db.execute(
                "SELECT id,message FROM groups WHERE message IS NOT NULL AND NOT closed AND expires<=?", (now,))]

    def mark_expired(self, group):
        with self.connect() as db:
            db.execute("UPDATE groups SET closed=1 WHERE id=?", (group,))

    def rooms(self):
        with self.connect() as db:
            return {r[0] for r in db.execute("SELECT channel FROM voice_rooms")}

    def room(self, channel, created):
        with self.connect() as db:
            if created:
                db.execute("INSERT OR IGNORE INTO voice_rooms VALUES (?)", (channel,))
            else:
                db.execute("DELETE FROM voice_rooms WHERE channel=?", (channel,))
