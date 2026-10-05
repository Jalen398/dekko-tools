"""Validated, atomic per-user configuration. No settings are kept in the repository."""
import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path


@dataclass(eq=True)
class Settings:
    schema_version: int = 1
    reduced_motion: bool = False
    theme: str = 'Midnight'
    exclusions: list[str] = field(default_factory=list)
    default_roots: list[str] = field(default_factory=list)
    log_level: str = 'INFO'

    @classmethod
    def parse(cls, values):
        if not isinstance(values, dict):
            raise ValueError('Settings must be an object')
        known = asdict(cls())
        for key, value in values.items():
            if key not in known or type(value) is not type(known[key]):
                raise ValueError('Unsupported settings field or type')
        result = cls(**values)
        if result.schema_version != 1 or result.theme not in ('Midnight', 'Deep Blue'):
            raise ValueError('Unsupported configuration version or theme')
        if result.log_level not in ('INFO', 'WARNING', 'ERROR'):
            raise ValueError('Unsupported log level')
        for paths in (result.exclusions, result.default_roots):
            if not all(isinstance(p, str) and p.strip() for p in paths):
                raise ValueError('Invalid directory list')
        return result


def load_settings(path: Path) -> tuple[Settings, str]:
    if not path.exists():
        return Settings(), ''
    try:
        return Settings.parse(json.loads(path.read_text(encoding='utf-8'))), ''
    except (ValueError, TypeError, OSError):
        backup = path.with_suffix(path.suffix + '.invalid')
        try:
            # Preserve earlier recovery copies rather than overwriting them.
            index = 1
            while backup.exists():
                backup = path.with_suffix(path.suffix + f'.invalid.{index}')
                index += 1
            backup.write_bytes(path.read_bytes())
        except OSError:
            return Settings(), 'Could not read or preserve settings. Defaults loaded; saving may fail.'
        return Settings(), 'Invalid settings preserved in a recovery copy. Defaults loaded.'


def save_settings(path: Path, settings: Settings) -> None:
    values = asdict(settings)
    Settings.parse(values)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='.settings-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(values, stream, indent=2)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)
