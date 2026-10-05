"""Real telemetry with monotonic rate calculation and independent unavailable fields."""
import os
import platform
import time
from dataclasses import asdict, dataclass

import psutil


class RateTracker:
    def __init__(self):
        self.previous = None

    def sample(self, sent: int, received: int, now: float):
        previous, self.previous = self.previous, (sent, received, now)
        if previous is None:
            return None, None
        old_sent, old_received, old_time = previous
        elapsed = now - old_time
        if elapsed <= 0 or sent < old_sent or received < old_received:
            return None, None
        return (sent - old_sent) / elapsed, (received - old_received) / elapsed


@dataclass(frozen=True)
class TelemetrySnapshot:
    cpu: float | None
    memory_percent: float | None
    memory_used: int | None
    memory_total: int | None
    disk_percent: float | None
    disk_free: int | None
    upload: float | None
    download: float | None
    uptime: float | None
    sampled_at: str
    warnings: tuple[str, ...]

    def to_dict(self):
        return asdict(self)


class TelemetryService:
    def __init__(self):
        self.rates = RateTracker()
        self.primed = False
        self.system_drive = os.environ.get('SystemDrive', 'C:') + '\\' if os.name == 'nt' else '/'

    def sample(self):
        warnings = []
        def read(label, fn, fallback):
            try:
                return fn()
            except (OSError, psutil.Error):
                warnings.append(label + ' unavailable')
                return fallback
        cpu = read('CPU', lambda: psutil.cpu_percent(interval=None), None)
        if not self.primed:
            cpu = None
            self.primed = True
        memory = read('Memory', psutil.virtual_memory, None)
        disk = read('Disk', lambda: psutil.disk_usage(self.system_drive), None)
        counters = read('Network', psutil.net_io_counters, None)
        upload, download = self.rates.sample(counters.bytes_sent, counters.bytes_recv, time.monotonic()) if counters else (None, None)
        uptime = read('Uptime', lambda: max(0, time.time() - psutil.boot_time()), None)
        return TelemetrySnapshot(cpu, memory.percent if memory else None, memory.used if memory else None,
                                 memory.total if memory else None, disk.percent if disk else None,
                                 disk.free if disk else None, upload, download, uptime,
                                 time.strftime('%H:%M:%S'), tuple(warnings)).to_dict()

    @staticmethod
    def system_info():
        return {'os': platform.system() + ' ' + platform.release(), 'architecture': platform.machine(),
                'processor': platform.processor() or 'Processor unavailable',
                'cores': psutil.cpu_count(logical=True) or 0}

    @staticmethod
    def adapters():
        stats = psutil.net_if_stats()
        return [{'name': name, 'connected': value.isup, 'speed': value.speed}
                for name, value in stats.items()]
