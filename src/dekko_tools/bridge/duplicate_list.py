"""Virtualized group/member rows with generation-local stable selection keys."""
from datetime import datetime
from uuid import uuid4

from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt, Slot


class DuplicateListModel(QAbstractListModel):
    NAMES = ('rowKind', 'rowKey', 'groupId', 'expanded', 'copyCount', 'redundantBytes',
             'path', 'relativePath', 'logicalBytes', 'modifiedText', 'extension')

    def __init__(self, parent=None):
        super().__init__(parent)
        self._groups = {}
        self._expanded = set()
        self._rows = []
        self._generation = uuid4().hex

    def roleNames(self):
        return {int(Qt.UserRole) + i: name.encode() for i, name in enumerate(self.NAMES)}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._rows)

    def _key(self, group, member):
        return f'{self._generation}/{group}/{member}'

    def _rebuild(self):
        self._rows = []
        for group in self._groups.values():
            self._rows.append((group.group_id, -1))
            if group.group_id in self._expanded:
                self._rows.extend((group.group_id, i) for i in range(len(group.members)))

    def replace(self, groups):
        self.beginResetModel()
        self._generation = uuid4().hex
        self._groups = {g.group_id: g for g in groups}
        self._expanded.clear()
        self._rebuild()
        self.endResetModel()

    def append(self, groups):
        new = [g for g in groups if g.group_id not in self._groups]
        if not new:
            return
        start = len(self._rows)
        self.beginInsertRows(QModelIndex(), start, start + len(new) - 1)
        for group in new:
            self._groups[group.group_id] = group
            self._rows.append((group.group_id, -1))
        self.endInsertRows()

    def toggle_group(self, group_id):
        if group_id not in self._groups:
            return
        self.beginResetModel()
        if group_id in self._expanded:
            self._expanded.remove(group_id)
        else:
            self._expanded.add(group_id)
        self._rebuild()
        self.endResetModel()

    def key_at(self, row):
        return self._key(*self._rows[row]) if 0 <= row < len(self._rows) else ''

    @Slot(str, result=int)
    def indexForKey(self, key):
        return next((i for i in range(len(self._rows)) if self.key_at(i) == key), -1)

    def entry_for_key(self, key):
        for group_id, member in self._rows:
            if member >= 0 and self._key(group_id, member) == key:
                return self._groups[group_id].members[member]
        return None

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid() or not 0 <= index.row() < len(self._rows):
            return None
        role_index = int(role) - int(Qt.UserRole)
        if not 0 <= role_index < len(self.NAMES):
            return None
        group_id, member = self._rows[index.row()]
        group = self._groups[group_id]
        entry = group.members[member] if member >= 0 else None
        modified = ''
        if entry:
            try:
                modified = datetime.fromtimestamp(entry.modified_ns / 1e9).astimezone().strftime('%Y-%m-%d %H:%M')
            except (ValueError, OSError, OverflowError):
                modified = 'Date unavailable'
        return ('member' if entry else 'group', self.key_at(index.row()), group_id,
                group_id in self._expanded, len(group.members), group.redundant_bytes,
                str(entry.path) if entry else '', entry.relative_path if entry else '',
                entry.logical_bytes if entry else group.size_bytes, modified,
                entry.path.suffix if entry else '')[role_index]
