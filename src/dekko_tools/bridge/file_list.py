"""Virtualized file rows; every mutation belongs to the Qt event thread."""
from datetime import datetime

from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt


class FileListModel(QAbstractListModel):
    NAMES = ('path', 'relativePath', 'logicalBytes', 'modifiedText', 'extension')

    def __init__(self, parent=None):
        super().__init__(parent)
        self._entries = []

    def roleNames(self):
        return {int(Qt.UserRole) + index: name.encode() for index, name in enumerate(self.NAMES)}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self._entries)

    def data(self, index, role=Qt.DisplayRole):
        entry = self.entry_at(index.row()) if index.isValid() else None
        if entry is None:
            return None
        role_index = int(role) - int(Qt.UserRole)
        if not 0 <= role_index < len(self.NAMES):
            return None
        if role_index == 3:
            try:
                return datetime.fromtimestamp(entry.modified_ns / 1_000_000_000).astimezone().strftime('%Y-%m-%d %H:%M')
            except (ValueError, OSError, OverflowError):
                return 'Date unavailable'
        return (str(entry.path), entry.relative_path, entry.logical_bytes, None, entry.path.suffix)[role_index]

    def append(self, entries):
        if entries:
            start = len(self._entries)
            self.beginInsertRows(QModelIndex(), start, start + len(entries) - 1)
            self._entries.extend(entries)
            self.endInsertRows()

    def replace(self, entries):
        self.beginResetModel()
        self._entries = list(entries)
        self.endResetModel()

    def entry_at(self, index):
        return self._entries[index] if 0 <= index < len(self._entries) else None
