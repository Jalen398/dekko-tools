"""Suite-local navigation, independent from UI widgets and service lifetimes."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Module:
    id: str
    title: str


@dataclass(frozen=True)
class Suite:
    id: str
    title: str
    modules: tuple[Module, ...]
    available: bool = False


def builtin_suites():
    return (
        Suite('pc_tools', 'PC Tools', tuple(Module(*pair) for pair in (
            ('dashboard', 'Dashboard'), ('cleaner', 'Storage Cleaner'),
            ('duplicates', 'Duplicate Finder'), ('large_files', 'Large Files'),
            ('security', 'Security'), ('network', 'Network'), ('settings', 'Settings'),
        )), True),
        Suite('messenger', 'Messenger Sender', (Module('overview', 'Overview'),), True),
        Suite('minecraft', 'Minecraft Tools', (Module('overview', 'Overview'),)),
    )


class Navigation:
    def __init__(self):
        self.suites: dict[str, Suite] = {}
        self.last_module: dict[str, str] = {}
        for suite in builtin_suites():
            self.register(suite)
        self.suite_id = 'pc_tools'

    @property
    def module_id(self):
        return self.last_module[self.suite_id]

    def register(self, suite: Suite):
        if suite.id in self.suites or not suite.modules:
            raise ValueError('Duplicate suite or empty module list')
        if len({module.id for module in suite.modules}) != len(suite.modules):
            raise ValueError('Duplicate module ID')
        self.suites[suite.id] = suite
        self.last_module[suite.id] = suite.modules[0].id

    def select_suite(self, suite_id: str):
        if suite_id not in self.suites:
            raise ValueError('Unknown suite')
        self.suite_id = suite_id

    def select_module(self, module_id: str):
        if not any(m.id == module_id for m in self.suites[self.suite_id].modules):
            raise ValueError('Unknown module')
        self.last_module[self.suite_id] = module_id
