"""One-use, revalidated confirmations; never interpret uninstall command strings."""
import os
from dataclasses import dataclass
from secrets import token_urlsafe
from threading import Lock
from uuid import uuid4

from .windows_apps import resolve_app
from .app_models import AppRecord


@dataclass(frozen=True)
class UninstallIntent:
    app_id: str
    registration_fingerprint: str
    action_kind: str
    confirmation_token: str
    app: AppRecord


@dataclass(frozen=True)
class UninstallResult:
    state: str
    observed_free_delta: int | None
    reason: str


class WindowsUninstallAdapter:
    def resolve(self, app_id):
        return resolve_app(app_id)

    def launch(self, app):
        if app.protected or app.action_kind != 'windows_settings':
            raise ValueError('Unsupported uninstall action')
        os.startfile('ms-settings:appsfeatures')
        return uuid4().hex


class UninstallService:
    def __init__(self, adapter=None):
        self.adapter = adapter or WindowsUninstallAdapter()
        self._pending = None
        self._revision = 0
        self._lock = Lock()

    def prepare(self, app_id):
        with self._lock:
            self._pending = None
            revision = self._revision
        app = self.adapter.resolve(app_id)
        if app is None or app.protected or app.action_kind != 'windows_settings':
            raise ValueError('App cannot be uninstalled here')
        with self._lock:
            if revision != self._revision:
                raise ValueError('Operation cancelled')
            self._pending = UninstallIntent(app.app_id, app.registration_fingerprint,
                                            app.action_kind, token_urlsafe(32), app)
            return self._pending

    def cancel(self):
        with self._lock:
            self._pending = None
            self._revision += 1

    def launch(self, intent, confirmation_token):
        with self._lock:
            pending, self._pending = self._pending, None
            revision = self._revision
        if pending != intent or intent.confirmation_token != confirmation_token:
            raise ValueError('Confirmation is missing or expired')
        app = self.adapter.resolve(intent.app_id)
        if (app is None or app.protected or app.registration_fingerprint != intent.registration_fingerprint
                or app.action_kind != intent.action_kind):
            raise ValueError('App changed; refresh and confirm again')
        with self._lock:
            if revision != self._revision:
                raise ValueError('Operation cancelled')
            return self.adapter.launch(app)

    def verify(self, intent):
        try:
            app = self.adapter.resolve(intent.app_id)
        except (OSError, ValueError, RuntimeError):
            return UninstallResult('unable_to_verify', None, 'Inventory could not verify removal')
        return UninstallResult('removed' if app is None else 'still_installed', None,
                               'Observed free-space change unavailable')
