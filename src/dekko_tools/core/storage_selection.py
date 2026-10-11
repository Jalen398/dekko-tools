"""Snapshot-only file selection; directory selections never mean recursive deletion."""
from ..services.storage_models import SelectionProjection, StorageReview


class StorageSelection:
    def __init__(self, snapshot):
        self.snapshot = snapshot
        self.nodes = {n.id: n for n in snapshot.nodes}
        self.children = dict(snapshot.children)
        self.selected = set()
        self.eligible = {}
        for node in reversed(snapshot.nodes):
            self.eligible[node.id] = (int(node.eligible) if node.kind == 'file' else
                                     sum(self.eligible[i] for i in self.children[node.id]))

    def set_checked(self, node_id, checked):
        if node_id not in self.nodes or not self.nodes[node_id].eligible:
            raise ValueError('Unavailable selection')
        pending = [node_id]
        while pending:
            current = pending.pop()
            node = self.nodes[current]
            if node.kind == 'directory':
                pending.extend(self.children[current])
            elif node.eligible:
                if checked:
                    self.selected.add(current)
                else:
                    self.selected.discard(current)
        return self.projection()

    def projection(self):
        counts = {}
        for node in reversed(self.snapshot.nodes):
            counts[node.id] = (int(node.id in self.selected) if node.kind == 'file' else
                               sum(counts[i] for i in self.children[node.id]))
        return SelectionProjection(self.snapshot.generation, frozenset(self.selected), tuple(counts.items()),
                                   tuple(self.eligible.items()),
                                   sum(self.nodes[i].logical_bytes or 0 for i in self.selected))

    def review(self):
        ordered = tuple(sorted(self.selected, key=lambda i: (-(self.nodes[i].logical_bytes or 0),
                                                             str(self.nodes[i].path), i)))
        eligible = sum(n.kind == 'file' and n.eligible for n in self.nodes.values())
        protected = sum(n.kind == 'file' and not n.eligible for n in self.nodes.values())
        return StorageReview(self.snapshot.generation, ordered,
                             sum(self.nodes[i].logical_bytes or 0 for i in ordered),
                             eligible - len(ordered), protected)
