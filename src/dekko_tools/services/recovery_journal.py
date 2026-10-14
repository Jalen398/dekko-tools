"""Durable per-file intents; no filesystem mutation or automatic replay."""
from dataclasses import asdict, replace
import json
from pathlib import Path
import sqlite3

from .recovery_models import FileStamp, RecoveryEntry, RecoveryRoot

_FINISH = {
    'stored': {'uncertain'},
    'preparing-move': {'stored', 'uncertain', 'restored'},
    'preparing-restore': {'restored', 'stored', 'conflict', 'uncertain'},
    'preparing-purge': {'deleted', 'stored', 'uncertain'},
    'uncertain': {'stored', 'restored', 'uncertain'},
    'conflict': {'stored', 'conflict', 'uncertain'},
}


def encode(entry):
    return json.dumps(asdict(entry), default=str, ensure_ascii=False)


def decode(text):
    data = json.loads(text)
    if 'pending_action' not in data:
        state = data.get('state', '')
        data['pending_action'] = state.removeprefix('preparing-') if state.startswith('preparing-') else None
    data['original'] = Path(data['original'])
    data['root'] = RecoveryRoot(Path(data['root']['path']), data['root']['volume_id'], data['root']['file_id'])
    data['stamp'] = FileStamp(**data['stamp'])
    data['ancestors'] = tuple(tuple(row) for row in data['ancestors'])
    if any(len(row) != 3 or not Path(row[0]).is_absolute() or not row[1]
           or type(row[2]) is not int or row[2] <= 0 for row in data['ancestors']):
        raise ValueError('Invalid ancestor record')
    if type(data['revision']) is not int or type(data['acknowledged']) is not bool:
        raise ValueError('Invalid record types')
    return RecoveryEntry(**data)


class RecoveryJournal:
    def __init__(self, root):
        self.root = root
        path = root.path.parent / 'journal.sqlite3'
        existed = path.exists()
        self.db = sqlite3.connect(path, timeout=0, isolation_level=None)
        try:
            if self.db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
                raise ValueError('Journal integrity unavailable')
            version = self.db.execute('PRAGMA user_version').fetchone()[0]
            if existed and version != 1:
                raise ValueError('Unrecognized recovery journal')
            self.db.execute('PRAGMA synchronous=FULL')
            if not existed:
                self.db.execute('BEGIN IMMEDIATE')
                self.db.execute('CREATE TABLE entries (id TEXT PRIMARY KEY, revision INTEGER NOT NULL, data TEXT NOT NULL)')
                self.db.execute('PRAGMA user_version=1')
                self.db.commit()
            self.entries()  # Validate before accepting any writes.
        except BaseException:
            self.db.close()
            raise

    def entries(self):
        rows = self.db.execute('SELECT id, revision, data FROM entries ORDER BY id').fetchall()
        entries = tuple(decode(row[2]) for row in rows)
        if any((e.entry_id, e.revision) != row[:2] for e, row in zip(entries, rows)):
            raise ValueError('Journal record index mismatch')
        if any(e.root != self.root for e in entries):
            raise ValueError('Recovery root registration mismatch')
        return entries

    def _get(self, key):
        row = self.db.execute('SELECT data FROM entries WHERE id=?', (key,)).fetchone()
        return decode(row[0]) if row else None

    def _write(self, entry):
        self.db.execute('INSERT OR REPLACE INTO entries VALUES (?, ?, ?)',
                        (entry.entry_id, entry.revision, encode(entry)))
        return entry

    def begin(self, entry, action):
        if action not in {'move', 'restore', 'purge'} or entry.root != self.root:
            raise ValueError('Invalid recovery action')
        self.db.execute('BEGIN IMMEDIATE')
        try:
            current = self._get(entry.entry_id)
            if action == 'move':
                if current is not None or entry.state != 'preparing-move':
                    raise ValueError('Move intent already exists')
            elif current != entry or entry.state != 'stored' or (action == 'purge' and not entry.acknowledged):
                raise ValueError('Stale or unavailable recovery entry')
            pending = replace(entry, state='preparing-' + action, pending_action=action, revision=entry.revision + 1)
            self._write(pending)
            self.db.commit()
            return pending
        except BaseException:
            self.db.rollback()
            raise

    def finish(self, entry_id, expected_revision, state, stamp=None):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            current = self._get(entry_id)
            if (current is None or current.revision != expected_revision
                    or state not in _FINISH.get(current.state, ())):
                raise ValueError('Invalid recovery transition')
            result = replace(current, state=state, revision=current.revision + 1,
                             stamp=stamp or current.stamp,
                             pending_action=current.pending_action if state in {'uncertain', 'conflict'} else None)
            self._write(result)
            self.db.commit()
            return result
        except BaseException:
            self.db.rollback()
            raise

    def acknowledge(self, entry_id, expected_revision):
        self.db.execute('BEGIN IMMEDIATE')
        try:
            current = self._get(entry_id)
            if current is None or current.revision != expected_revision:
                raise ValueError('Stale recovery result')
            if current.state in {'restored', 'deleted'}:
                self.db.execute('DELETE FROM entries WHERE id=?', (entry_id,))
            elif current.state == 'stored':
                self._write(replace(current, acknowledged=True, revision=current.revision + 1))
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def close(self):
        self.db.close()
