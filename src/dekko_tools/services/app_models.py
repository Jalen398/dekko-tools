"""Immutable installed-app inventory, separate from file cleanup selections."""
from dataclasses import dataclass


@dataclass(frozen=True)
class AppRecord:
    app_id: str
    name: str
    publisher: str
    scope: str
    source: str
    estimated_bytes: int | None
    icon_reference: str | None
    executable_paths: tuple[str, ...]
    protected: bool
    registration_fingerprint: str
    action_kind: str
    version: str = ''
    native_identity: str = ''


@dataclass(frozen=True)
class AppInventory:
    generation: str
    apps: tuple[AppRecord, ...]
    complete: bool
    issues: tuple[str, ...]
