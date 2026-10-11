"""Qt-thread row model for immutable app view projections."""
from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt


def size_text(value):
    if value is None:
        return 'Unknown'
    for divisor, unit in ((2**40, 'TiB'), (2**30, 'GiB'), (2**20, 'MiB'), (2**10, 'KiB')):
        if value >= divisor:
            return f'{value / divisor:.2f} {unit}'
    return f'{value} bytes'


class RowModel(QAbstractListModel):
    def __init__(self, names, parent=None):
        super().__init__(parent)
        self.names = names
        self.rows = ()

    def roleNames(self):
        return {int(Qt.UserRole) + i: name.encode() for i, name in enumerate(self.names)}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.DisplayRole):
        offset = int(role) - int(Qt.UserRole)
        if index.isValid() and 0 <= index.row() < len(self.rows) and 0 <= offset < len(self.names):
            return self.rows[index.row()].get(self.names[offset])
        return None

    def replace(self, rows):
        self.beginResetModel()
        self.rows = tuple(rows)
        self.endResetModel()


class AppListModel(RowModel):
    def __init__(self, parent=None):
        super().__init__(('appId', 'name', 'publisher', 'sizeText', 'exactBytesText',
                          'sizeKnown', 'lastOpenedText', 'iconUrl', 'actionAvailable'), parent)
