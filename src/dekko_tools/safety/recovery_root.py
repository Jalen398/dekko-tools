"""Private registered recovery storage and cross-process admission on Windows."""
from contextlib import ExitStack, contextmanager
import hashlib
import json
import os
from pathlib import Path
import re

from .windows_recovery import NativeRecoveryApi
from ..services.recovery_models import RecoveryRoot


class SecurityApi:
    def __init__(self):
        self.api = NativeRecoveryApi()
        c, w = self.api.c, self.api.w
        self.c, self.w = c, w
        self.k = c.WinDLL('kernel32', use_last_error=True)
        self.a = c.WinDLL('advapi32', use_last_error=True)
        self.free = self.k.LocalFree
        self.free.argtypes, self.free.restype = [w.HLOCAL], w.HLOCAL
        process = self.k.GetCurrentProcess
        process.restype = w.HANDLE
        token = w.HANDLE()
        opener = self.a.OpenProcessToken
        opener.argtypes, opener.restype = [w.HANDLE, w.DWORD, c.POINTER(w.HANDLE)], w.BOOL
        self.api._check(opener(process(), 8, c.byref(token)))
        try:
            get = self.a.GetTokenInformation
            get.argtypes = [w.HANDLE, c.c_int, w.LPVOID, w.DWORD, c.POINTER(w.DWORD)]
            get.restype = w.BOOL
            size = w.DWORD()
            get(token, 1, None, 0, c.byref(size))
            data = c.create_string_buffer(size.value)
            self.api._check(get(token, 1, data, len(data), c.byref(size)))
            sid = c.cast(data, c.POINTER(c.c_void_p))[0]
            out = w.LPWSTR()
            convert = self.a.ConvertSidToStringSidW
            convert.argtypes, convert.restype = [w.LPVOID, c.POINTER(w.LPWSTR)], w.BOOL
            self.api._check(convert(sid, c.byref(out)))
            try:
                self.sid = out.value
            finally:
                self.free(out)
        finally:
            self.api.close(token)
        self.sddl = f'O:{self.sid}D:P(A;OICI;FA;;;SY)(A;OICI;FA;;;{self.sid})'
        self.expected = self.canonical_descriptor(self.sddl)

    def canonical_descriptor(self, text):
        c, w = self.c, self.w
        descriptor, out = c.c_void_p(), w.LPWSTR()
        parse = self.a.ConvertStringSecurityDescriptorToSecurityDescriptorW
        parse.argtypes = [w.LPCWSTR, w.DWORD, c.POINTER(c.c_void_p), c.POINTER(w.DWORD)]
        parse.restype = w.BOOL
        render = self.a.ConvertSecurityDescriptorToStringSecurityDescriptorW
        render.argtypes = [w.LPVOID, w.DWORD, w.DWORD, c.POINTER(w.LPWSTR), c.POINTER(w.DWORD)]
        render.restype = w.BOOL
        self.api._check(parse(text, 1, c.byref(descriptor), None))
        try:
            self.api._check(render(descriptor, 1, 5, c.byref(out), None))
            return out.value
        finally:
            if out:
                self.free(out)
            self.free(descriptor)

    def create_directory(self, path):
        c, w = self.c, self.w
        descriptor = c.c_void_p()
        convert = self.a.ConvertStringSecurityDescriptorToSecurityDescriptorW
        convert.argtypes = [w.LPCWSTR, w.DWORD, c.POINTER(c.c_void_p), c.POINTER(w.DWORD)]
        convert.restype = w.BOOL
        self.api._check(convert(self.sddl, 1, c.byref(descriptor), None))
        class Attributes(c.Structure):
            _fields_ = [('length', w.DWORD), ('descriptor', w.LPVOID), ('inherit', w.BOOL)]
        attrs = Attributes(c.sizeof(Attributes), descriptor, False)
        create = self.k.CreateDirectoryW
        create.argtypes, create.restype = [w.LPCWSTR, c.POINTER(Attributes)], w.BOOL
        try:
            self.api._check(create(str(path), c.byref(attrs)))
        finally:
            self.free(descriptor)

    def verify(self, path):
        c, w = self.c, self.w
        descriptor, owner = c.c_void_p(), c.c_void_p()
        get = self.a.GetNamedSecurityInfoW
        get.argtypes = [w.LPWSTR, c.c_int, w.DWORD, w.LPVOID, w.LPVOID, w.LPVOID, w.LPVOID, w.LPVOID]
        get.restype = w.DWORD
        error = get(str(path), 1, 5, c.byref(owner), None, None, None, c.byref(descriptor))
        if error:
            raise c.WinError(error)
        convert = self.a.ConvertSecurityDescriptorToStringSecurityDescriptorW
        convert.argtypes = [w.LPVOID, w.DWORD, w.DWORD, c.POINTER(w.LPWSTR), c.POINTER(w.DWORD)]
        convert.restype = w.BOOL
        out = w.LPWSTR()
        try:
            self.api._check(convert(descriptor, 1, 5, c.byref(out), None))
            text = out.value
            self.last_descriptor = text
            prefix = text.split('(', 1)[0]
            aces = re.findall(r'\(([^()]*)\)', text)
            expected = set(re.findall(r'\(([^()]*)\)', self.expected))
            if prefix != self.expected.split('(', 1)[0] or len(aces) != 2 or set(aces) != expected:
                raise ValueError('Recovery permissions changed')
        finally:
            if out:
                self.free(out)
            self.free(descriptor)


def register_recovery_root(location):
    """Register a new root, or verify its durable identity; never adopt contents."""
    security = SecurityApi()
    api = security.api
    location = Path(location)
    if not location.is_absolute() or not api.supported(location):
        raise ValueError('Unsupported recovery volume')
    with ExitStack() as stack:
        for parent in reversed(location.parents):
            stack.enter_context(api.opened(parent, directory=True))
        created = not location.exists()
        if created:
            security.create_directory(location)
        stack.enter_context(api.opened(location, directory=True))
        security.verify(location)
        objects = location / 'objects'
        if created:
            security.create_directory(objects)
        h = stack.enter_context(api.opened(objects, directory=True))
        security.verify(objects)
        stamp = api.stamp(h)
        root = RecoveryRoot(objects, stamp.volume_id, stamp.file_id)
        manifest = location / 'registration.json'
        identity = {'volume_id': root.volume_id, 'file_id': root.file_id}
        if created:
            with manifest.open('x', encoding='utf-8') as stream:
                json.dump(identity, stream)
                stream.flush()
                os.fsync(stream.fileno())
        else:
            with api.opened(manifest) as manifest_handle:
                if api.stamp(manifest_handle).links != 1:
                    raise ValueError('Registration has additional links')
                if json.loads(api.read_small(manifest_handle).decode('utf-8')) != identity:
                    raise ValueError('Unregistered or replaced recovery root')
        return root


@contextmanager
def validate_known_roots(api, local, profile):
    """Pin both known-folder ancestor chains through registration."""
    with ExitStack() as stack:
        handles = []
        for path in (local, profile):
            for ancestor in (*reversed(path.parents), path):
                handle = stack.enter_context(api.opened(ancestor, directory=True))
            handles.append(handle)
        if api.stamp(handles[0]).volume_id != api.stamp(handles[1]).volume_id:
            raise ValueError('Recovery requires the profile volume')
        yield


def open_recovery_root():
    security = SecurityApi()
    c, w = security.c, security.w
    known = c.WinDLL('shell32').SHGetFolderPathW
    known.argtypes, known.restype = [w.HWND, c.c_int, w.HANDLE, w.DWORD, w.LPWSTR], c.c_long
    def folder(identifier):
        out = c.create_unicode_buffer(32768)
        if known(None, identifier, None, 0, out) != 0:
            raise OSError('Known folder unavailable')
        return Path(out.value)
    local, profile = folder(0x1c), folder(0x28)
    with validate_known_roots(security.api, local, profile), ExitStack() as stack:
        parent = local / 'DekkoTools'
        parent.mkdir(exist_ok=True)
        stack.enter_context(security.api.opened(parent, directory=True))
        return register_recovery_root(parent / 'Recovery')


class RecoveryMutex:
    def __init__(self, root):
        security = SecurityApi()
        self.api = security.api
        w = security.w
        key = hashlib.sha256(f'{security.sid}:{root.volume_id}:{root.file_id}'.encode()).hexdigest()
        create = security.k.CreateMutexW
        create.argtypes, create.restype = [w.LPVOID, w.BOOL, w.LPCWSTR], w.HANDLE
        self.handle = create(None, False, 'Global\\DekkoRecovery-' + key)
        self.api._check(self.handle)
        self.wait = security.k.WaitForSingleObject
        self.wait.argtypes, self.wait.restype = [w.HANDLE, w.DWORD], w.DWORD
        self.release = security.k.ReleaseMutex
        self.release.argtypes, self.release.restype = [w.HANDLE], w.BOOL
        self.abandoned = False

    def __enter__(self):
        result = self.wait(self.handle, 0)
        if result not in (0, 0x80):
            self.api.close(self.handle)
            raise RuntimeError('Recovery is active in another process')
        self.abandoned = result == 0x80
        return self

    def __exit__(self, *args):
        self.release(self.handle)
        self.api.close(self.handle)
