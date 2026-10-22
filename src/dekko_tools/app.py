"""Qt composition root. Python services stay independent of QML presentation."""
import logging
import os
import sys
from dataclasses import asdict, replace
from logging.handlers import RotatingFileHandler
from pathlib import Path

from platformdirs import user_config_path, user_log_path
from PySide6.QtCore import Property, QEvent, QMetaObject, QObject, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QGuiApplication, QIcon
from PySide6.QtQml import QQmlApplicationEngine

from .bridge.messenger import MessengerBridge
from .bridge.security import SecurityBridge
from .core.messenger_worker import MessengerWorker
from .services.messenger_service import MessengerService
from .services.messenger_browser import MessengerBrowser
from platformdirs import user_data_path

from .bridge.file_tools import FileToolsBridge
from .bridge.apps import AppsBridge
from .bridge.storage import StorageBridge
from .bridge.recovery import RecoveryBridge
from .core.recovery_worker import RecoveryWorker
from .services.recovery_runtime import recovery_session
from .bridge.duplicates import DuplicatesBridge
from .core.config import load_settings, save_settings
from .core.navigation import Navigation
from .core.file_scan_coordinator import FileScanCoordinator
from .core.tasks import TaskManager
from .services.telemetry import TelemetryService


def qml_path():
    return Path(__file__).parent / 'ui' / 'Main.qml'


class Controller(QObject):
    closeReady = Signal()
    changed = Signal()
    metricsChanged = Signal()
    settingsChanged = Signal()
    activityChanged = Signal()

    def __init__(self, config_path=None, start=True):
        super().__init__()
        self.navigation = Navigation()
        self.config_path = config_path or user_config_path('DekkoTools', appauthor=False) / 'settings.json'
        self.settings, warning = load_settings(self.config_path)
        self.file_scans = FileScanCoordinator(self)
        self._file_tools = FileToolsBridge(self, settings_provider=lambda: self.settings, coordinator=self.file_scans)
        self._duplicate_tools = DuplicatesBridge(self, coordinator=self.file_scans, settings_provider=lambda: self.settings)
        self._storage_tools = StorageBridge(self, coordinator=self.file_scans, settings_provider=lambda: self.settings)
        self._apps_tools = AppsBridge(self, coordinator=self.file_scans,
                                      marker_path=self.config_path.parent / 'uninstall-pending')
        self._recovery_worker = RecoveryWorker(lambda: recovery_session(self._storage_tools.policy_factory), self)
        self._recovery_tools = RecoveryBridge(self._storage_tools, self.file_scans, self._recovery_worker, self)
        self._messenger_worker = MessengerWorker(lambda: MessengerService(MessengerBrowser(user_data_path('DekkoTools', appauthor=False) / 'messenger-profile')), self)
        self._messenger_tools = MessengerBridge(self._messenger_worker, self)
        self._security_tools = SecurityBridge(self)
        self._close_timer = QTimer(self)
        self._close_timer.setInterval(50)
        self._close_timer.timeout.connect(self._finish_close)
        self._security_tools.closeApproved.connect(self._close_timer.start)
        self._quit_requested = False
        self._stopped = False
        self._metrics = {}
        self._history = []
        self._adapters = []
        self._activity = []
        self._notice = warning
        self._status = 'CONNECTING'
        self.service = TelemetryService()
        self._system = self.service.system_info()
        self.tasks = TaskManager(self)
        self.tasks.finished.connect(self._finished)
        self.tasks.failed.connect(self._failed)
        self._telemetry_id = None
        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self.refresh)
        self.record('Control center opened. No files changed.')
        if warning:
            self.record(warning)
        if start:
            if os.name == 'nt':
                self.file_scans.set_recovery_block('recovery', True)
                self._recovery_tools.refresh()
            self._timer.start()
            self.refresh()

    @Property(QObject, constant=True)
    def securityTools(self):
        return self._security_tools

    @Property(QObject, constant=True)
    def messengerTools(self):
        return self._messenger_tools

    @Property(QObject, constant=True)
    def recoveryTools(self):
        return self._recovery_tools

    @Property(QObject, constant=True)
    def storageTools(self):
        return self._storage_tools

    @Property(QObject, constant=True)
    def appsTools(self):
        return self._apps_tools

    @Property(QObject, constant=True)
    def fileTools(self):
        return self._file_tools

    @Property(QObject, constant=True)
    def duplicateTools(self):
        return self._duplicate_tools

    @Property(str, notify=changed)
    def suiteId(self):
        return self.navigation.suite_id

    @Property(str, notify=changed)
    def moduleId(self):
        return self.navigation.module_id

    @Property(str, notify=changed)
    def pageTitle(self):
        if self.suiteId != 'pc_tools':
            return self.navigation.suites[self.suiteId].title
        return next(m.title for m in self.navigation.suites['pc_tools'].modules if m.id == self.moduleId)

    @Property('QVariantList', constant=True)
    def suites(self):
        return [{'id': s.id, 'title': s.title} for s in self.navigation.suites.values()]

    @Property('QVariantList', notify=changed)
    def modules(self):
        return [asdict(m) for m in self.navigation.suites[self.suiteId].modules]

    @Property('QVariantMap', notify=metricsChanged)
    def metrics(self):
        return self._metrics

    @Property('QVariantList', notify=metricsChanged)
    def history(self):
        return self._history

    @Property('QVariantList', notify=metricsChanged)
    def adapters(self):
        return self._adapters

    @Property('QVariantMap', constant=True)
    def systemInfo(self):
        return self._system

    @Property(str, notify=metricsChanged)
    def status(self):
        return self._status

    @Property('QVariantList', notify=activityChanged)
    def activity(self):
        return self._activity

    @Property(str, notify=settingsChanged)
    def notice(self):
        return self._notice

    @Property(bool, notify=settingsChanged)
    def reducedMotion(self):
        return self.settings.reduced_motion

    @Property(str, notify=settingsChanged)
    def theme(self):
        return self.settings.theme

    @Slot(str)
    def selectSuite(self, suite_id):
        self.navigation.select_suite(suite_id)
        self.changed.emit()

    @Slot(str)
    def selectModule(self, module_id):
        self.navigation.select_module(module_id)
        self.changed.emit()

    @Slot()
    def nextSuite(self):
        suites = list(self.navigation.suites)
        self.selectSuite(suites[(suites.index(self.suiteId) + 1) % len(suites)])

    @Slot(str, result=bool)
    def runCommand(self, query):
        query = query.strip().casefold()
        if not query:
            return False
        matches = [(s.id, m.id) for s in self.navigation.suites.values() for m in s.modules
                   if query in m.title.casefold() or query in s.title.casefold()]
        if not matches:
            return False
        self.selectSuite(matches[0][0])
        self.selectModule(matches[0][1])
        return True

    @Slot(bool, str)
    def savePreferences(self, reduced_motion, theme):
        candidate = replace(self.settings, reduced_motion=reduced_motion, theme=theme)
        try:
            save_settings(self.config_path, candidate)
        except (OSError, ValueError):
            self._notice = 'Settings could not be saved. Your previous preferences remain active.'
        else:
            self.settings = candidate
            self._notice = 'Preferences saved.'
            self.record('Appearance preferences saved.')
        self.settingsChanged.emit()

    def record(self, message):
        from datetime import datetime
        self._activity = [{'time': datetime.now().strftime('%H:%M'), 'message': message}, *self._activity][:20]
        logging.getLogger('dekko').info(message)
        self.activityChanged.emit()

    @Slot()
    def refresh(self):
        if self._telemetry_id is not None:
            return
        def sample(cancel):
            metrics = self.service.sample()
            try:
                adapters = self.service.adapters()
            except OSError:
                adapters = []
                metrics['warnings'] = (*metrics['warnings'], 'Adapter details unavailable')
            return {'metrics': metrics, 'adapters': adapters}
        try:
            self._telemetry_id = self.tasks.submit('pc_tools', 'dashboard', sample)
        except RuntimeError:
            pass

    def _finished(self, task_id, suite, module, result):
        if task_id != self._telemetry_id:
            return
        self._telemetry_id = None
        self._metrics = result['metrics']
        self._adapters = result['adapters']
        self._status = 'PARTIAL DATA' if self._metrics['warnings'] else 'SYSTEM READY'
        self._history = [*self._history, {'download': self._metrics['download'],
                                        'upload': self._metrics['upload']}][-60:]
        self.metricsChanged.emit()

    def _failed(self, task_id, suite, module, reason):
        if task_id == self._telemetry_id:
            self._telemetry_id = None
            self._status = 'TELEMETRY UNAVAILABLE'
            self._metrics = {}
            self._adapters = []
            self._history = [*self._history, {'download': None, 'upload': None}][-60:]
            self.metricsChanged.emit()
            if not self._activity or self._activity[0]['message'] != 'Telemetry temporarily unavailable.':
                self.record('Telemetry temporarily unavailable.')

    @Slot(result=bool)
    def requestClose(self):
        security_closed = self._security_tools.request_close()
        if self._security_tools.closeNeedsConfirmation:
            return False
        recovery_closed = self._recovery_tools.request_close()
        messenger_closed = self._messenger_tools.request_close()
        if recovery_closed and messenger_closed and security_closed:
            return True
        self._close_timer.start()
        return False

    def _finish_close(self):
        security_closed = self._security_tools.request_close()
        recovery_closed = self._recovery_tools.request_close()
        messenger_closed = self._messenger_tools.request_close()
        if recovery_closed and messenger_closed and security_closed:
            self._close_timer.stop()
            self.closeReady.emit()
            if self._quit_requested:
                QGuiApplication.quit()

    @Slot()
    def cancelClose(self):
        self._quit_requested = False
        self._close_timer.stop()
        self._security_tools.keepOpen()

    def eventFilter(self, watched, event):
        if event.type() == QEvent.Quit:
            self._quit_requested = True
            if not self.requestClose():
                return True
        return super().eventFilter(watched, event)

    @Slot()
    def shutdown(self):
        if self._stopped:
            return
        self._stopped = True
        self._close_timer.stop()
        self._security_tools.shutdown()
        self._messenger_tools.shutdown()
        self._recovery_tools.shutdown()
        self._timer.stop()
        self.tasks.shutdown()
        self._file_tools.shutdown()
        self._duplicate_tools.shutdown()
        self._storage_tools.shutdown()
        self._apps_tools.shutdown()
        self.file_scans.shutdown()


def configure_logging():
    folder = user_log_path('DekkoTools', appauthor=False)
    folder.mkdir(parents=True, exist_ok=True)
    handler = RotatingFileHandler(folder / 'dekko.log', maxBytes=256_000, backupCount=2, encoding='utf-8')
    handler.setFormatter(logging.Formatter('%(asctime)s %(levelname)s %(message)s'))
    logger = logging.getLogger('dekko')
    logger.setLevel(logging.INFO)
    logger.addHandler(handler)


def main():
    app = QGuiApplication(sys.argv)
    app.setApplicationName('Dekko Tools')
    app.setOrganizationName('Dekko')
    app.setWindowIcon(QIcon(str(Path(__file__).parent / 'assets' / 'dekko.ico')))
    try:
        configure_logging()
    except OSError:
        pass
    controller = Controller()
    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty('backend', controller)
    engine.load(QUrl.fromLocalFile(str(qml_path())))
    if not engine.rootObjects():
        controller.shutdown()
        return 1
    QMetaObject.invokeMethod(engine.rootObjects()[0], 'showIntro')
    app.installEventFilter(controller)
    app.aboutToQuit.connect(controller.shutdown)
    return app.exec()
