"""SQLite transactions, local credentials and a verified audit journal."""

from contextlib import closing, contextmanager
from hashlib import scrypt, sha256
from hmac import compare_digest
import json
import os
from pathlib import Path
import re
from secrets import token_bytes, token_hex, token_urlsafe
import sqlite3
import time

ROLES = frozenset({'buyer', 'receiver', 'supplier1', 'supplier2', 'supplier3',
                   'agent', 'reviewer', 'worker', 'auditor'})
NAME = re.compile(r'[A-Za-z0-9_-]{1,48}')
APP_ID = 0x534D4257
SESSION_SECONDS = 8 * 60 * 60
SCHEMA = """
CREATE TABLE metadata (id INTEGER PRIMARY KEY CHECK(id=1), wallet TEXT NOT NULL,
                       head TEXT NOT NULL);
CREATE TABLE users (name TEXT PRIMARY KEY, role TEXT NOT NULL, salt BLOB NOT NULL,
                    verifier BLOB NOT NULL);
CREATE TABLE sessions (token BLOB PRIMARY KEY, actor TEXT NOT NULL REFERENCES users(name),
                       expires INTEGER NOT NULL);
CREATE TABLE events (id INTEGER PRIMARY KEY, actor TEXT NOT NULL, action_key TEXT,
                     request_hash TEXT NOT NULL, body TEXT NOT NULL, digest TEXT NOT NULL,
                     UNIQUE(actor, action_key));
"""


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=True, allow_nan=False)


def fingerprint(value):
    return sha256(encode(value).encode('ascii')).hexdigest()


def password_hash(password, salt):
    return scrypt(password.encode(), salt=salt, n=2**14, r=8, p=2, dklen=32, maxmem=64 * 2**20)


def password_ok(value):
    return type(value) is str and 12 <= len(value) <= 128 and all(
        not 0xD800 <= ord(char) <= 0xDFFF for char in value
    )


class Store:
    def __init__(self, path):
        self.path = Path(path).resolve()

    def initialize(self, users):
        accounts = []
        for name, (role, password) in users.items():
            if not NAME.fullmatch(name) or role not in ROLES or not password_ok(password):
                raise ValueError('Use a valid role, username and a password of 12–128 characters.')
            salt = token_bytes(16)
            accounts.append((name, role, salt, password_hash(password, salt)))
        if not accounts:
            raise ValueError('Create at least one local account.')
        os.close(os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('PRAGMA journal_mode=WAL')
            db.execute('PRAGMA synchronous=FULL')
            db.executescript(f'BEGIN IMMEDIATE; PRAGMA application_id={APP_ID}; PRAGMA user_version=1;' + SCHEMA)
            wallet = token_hex(16)
            db.execute('INSERT INTO metadata VALUES (1, ?, ?)', (wallet, fingerprint(wallet)))
            db.executemany('INSERT INTO users VALUES (?,?,?,?)', accounts)

    @contextmanager
    def transaction(self, *, write=False):
        uri = self.path.as_uri() + '?mode=rw'
        with closing(sqlite3.connect(uri, uri=True, timeout=15)) as db, db:
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('PRAGMA synchronous=FULL')
            db.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
            if (db.execute('PRAGMA application_id').fetchone() != (APP_ID,)
                    or db.execute('PRAGMA user_version').fetchone() != (1,)
                    or db.execute('PRAGMA quick_check(1)').fetchone() != ('ok',)
                    or db.execute('PRAGMA foreign_key_check').fetchone() is not None):
                raise RuntimeError('Wallet storage is damaged or has an unsupported schema.')
            yield db

    def login(self, username, password):
        if type(username) is not str or not NAME.fullmatch(username) or not password_ok(password):
            raise PermissionError('Invalid username or password.')
        with self.transaction() as db:
            account = db.execute('SELECT salt,verifier FROM users WHERE name=?', (username,)).fetchone()
        salt, old = account or (bytes(16), bytes(32))
        if not compare_digest(password_hash(password, salt), old) or account is None:
            raise PermissionError('Invalid username or password.')
        token = token_urlsafe(32)
        now = int(time.time())
        with self.transaction(write=True) as db:
            db.execute('DELETE FROM sessions WHERE expires<=?', (now,))
            db.execute('INSERT INTO sessions VALUES (?,?,?)',
                       (sha256(token.encode()).digest(), username, now + SESSION_SECONDS))
        return token

    @staticmethod
    def identify(db, token):
        if type(token) is not str or re.fullmatch(r'[A-Za-z0-9_-]{43}', token) is None:
            return None
        return db.execute('SELECT users.name,users.role FROM sessions JOIN users ON actor=name '
                          'WHERE token=? AND expires>?',
                          (sha256(token.encode()).digest(), int(time.time()))).fetchone()

    def logout(self, token):
        with self.transaction(write=True) as db:
            if self.identify(db, token):
                db.execute('DELETE FROM sessions WHERE token=?', (sha256(token.encode()).digest(),))

    @staticmethod
    def journal(db):
        info = db.execute('SELECT wallet,head FROM metadata WHERE id=1').fetchone()
        if info is None:
            raise RuntimeError('Wallet journal metadata is missing.')
        wallet, saved = info
        head = fingerprint(wallet)
        events = []
        for seq, actor, key, request_hash, body, digest in db.execute('SELECT * FROM events ORDER BY id'):
            head = fingerprint([head, seq, actor, key, request_hash, body])
            if seq != len(events) + 1 or digest != head:
                raise RuntimeError('Wallet journal failed its integrity check.')
            content = json.loads(body)
            if content['answer']['id'] != seq:
                raise RuntimeError('Wallet journal contains an inconsistent decision ID.')
            events.append(dict(content, actor=actor, action_key=key, request_hash=request_hash,
                               digest=digest))
        if head != saved:
            raise RuntimeError('Wallet journal is incomplete.')
        return wallet, saved, events

    @staticmethod
    def append(db, head, seq, actor, key, request_hash, body):
        raw = encode(body)
        digest = fingerprint([head, seq, actor, key, request_hash, raw])
        db.execute('INSERT INTO events VALUES (?,?,?,?,?,?)', (seq, actor, key, request_hash, raw, digest))
        db.execute('UPDATE metadata SET head=? WHERE id=1', (digest,))
