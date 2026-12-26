"""Restrict local files containing scenario or report data."""

import ctypes
import os
import stat
from ctypes import wintypes
from pathlib import Path


def ensure_private_file(path: Path, *, newly_created: bool = False) -> None:
    """Keep a regular file accessible only to its current user/owner."""
    target = Path(path)
    if target.is_symlink() or not target.is_file():
        raise ValueError("private data path must be a regular file, not a link")
    if os.name == "nt":
        _set_windows_owner_acl(target, directory=False, newly_created=newly_created)
    else:
        os.chmod(target, stat.S_IRUSR | stat.S_IWUSR)
        if stat.S_IMODE(target.stat().st_mode) != 0o600:
            raise OSError("could not restrict private file permissions")


def ensure_private_directory(path: Path, *, newly_created: bool = False) -> None:
    """Protect an application-owned directory and new children on Windows."""
    target = Path(path)
    if target.is_symlink() or not target.is_dir():
        raise ValueError("private data directory must be a directory, not a link")
    if os.name == "nt":
        _set_windows_owner_acl(target, directory=True, newly_created=newly_created)
    else:
        os.chmod(target, stat.S_IRWXU)
        if stat.S_IMODE(target.stat().st_mode) != 0o700:
            raise OSError("could not restrict private directory permissions")


def create_private_file(path: Path) -> None:
    """Create a private file or tighten an existing regular file before use."""
    target = Path(path)
    flags = os.O_CREAT | os.O_EXCL | os.O_RDWR | getattr(os, "O_NOFOLLOW", 0)
    try:
        descriptor = os.open(target, flags, 0o600)
    except FileExistsError:
        ensure_private_file(target)
        return
    else:
        os.close(descriptor)
    try:
        ensure_private_file(target, newly_created=True)
    except BaseException:
        target.unlink(missing_ok=True)
        raise


def _set_windows_owner_acl(path: Path, *, directory: bool, newly_created: bool) -> None:
    """Give an application-created object its user owner and owner-only DACL."""
    win_dll = ctypes.WinDLL  # type: ignore[attr-defined]
    win_error = ctypes.WinError  # type: ignore[attr-defined]
    last_error = ctypes.get_last_error  # type: ignore[attr-defined]
    kernel = win_dll("kernel32", use_last_error=True)
    security = win_dll("advapi32", use_last_error=True)
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    security.OpenProcessToken.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.HANDLE),
    ]
    security.OpenProcessToken.restype = wintypes.BOOL
    security.GetTokenInformation.argtypes = [
        wintypes.HANDLE,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    security.GetTokenInformation.restype = wintypes.BOOL
    security.GetNamedSecurityInfoW.argtypes = [
        wintypes.LPWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    security.GetNamedSecurityInfoW.restype = wintypes.DWORD
    security.EqualSid.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    security.EqualSid.restype = wintypes.BOOL
    security.GetLengthSid.argtypes = [ctypes.c_void_p]
    security.GetLengthSid.restype = wintypes.DWORD
    security.InitializeAcl.argtypes = [ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD]
    security.InitializeAcl.restype = wintypes.BOOL
    security.AddAccessAllowedAce.argtypes = [
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
    ]
    security.AddAccessAllowedAce.restype = wintypes.BOOL
    security.AddAccessAllowedAceEx.argtypes = [
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
    ]
    security.AddAccessAllowedAceEx.restype = wintypes.BOOL
    security.SetNamedSecurityInfoW.argtypes = [
        wintypes.LPWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
    ]
    security.SetNamedSecurityInfoW.restype = wintypes.DWORD
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL

    class TokenUser(ctypes.Structure):
        _fields_ = [("sid", ctypes.c_void_p), ("attributes", wintypes.DWORD)]

    token = wintypes.HANDLE()
    if not security.OpenProcessToken(kernel.GetCurrentProcess(), 0x0008, ctypes.byref(token)):
        raise win_error(last_error())
    descriptor = ctypes.c_void_p()
    try:
        length = wintypes.DWORD()
        security.GetTokenInformation(token, 1, None, 0, ctypes.byref(length))
        if not length.value:
            raise win_error(last_error())
        user_buffer = ctypes.create_string_buffer(length.value)
        if not security.GetTokenInformation(token, 1, user_buffer, length, ctypes.byref(length)):
            raise win_error(last_error())
        user_sid = ctypes.cast(user_buffer, ctypes.POINTER(TokenUser)).contents.sid
        owner_sid = ctypes.c_void_p()
        code = security.GetNamedSecurityInfoW(
            str(path),
            1,
            0x00000001,
            ctypes.byref(owner_sid),
            None,
            None,
            None,
            ctypes.byref(descriptor),
        )
        if code:
            raise OSError(code, "could not read file owner")
        owner_matches = bool(security.EqualSid(user_sid, owner_sid))
        if not owner_matches and not newly_created:
            raise PermissionError("private data file must belong to the current Windows user")
        acl_size = 16 + security.GetLengthSid(user_sid)
        acl = ctypes.create_string_buffer(acl_size)
        if not security.InitializeAcl(acl, acl_size, 2):
            raise win_error(last_error())
        if directory:
            if not security.AddAccessAllowedAceEx(acl, 2, 0x03, 0x001F01FF, user_sid):
                raise win_error(last_error())
        elif not security.AddAccessAllowedAce(acl, 2, 0x001F01FF, user_sid):
            raise win_error(last_error())
        code = security.SetNamedSecurityInfoW(
            str(path),
            1,
            0x00000004 | 0x80000000 | (0x00000001 if not owner_matches else 0),
            user_sid if not owner_matches else None,
            None,
            acl,
            None,
        )
        if code:
            raise OSError(code, "could not restrict file ACL")
        verified_owner = ctypes.c_void_p()
        verified_descriptor = ctypes.c_void_p()
        try:
            code = security.GetNamedSecurityInfoW(
                str(path),
                1,
                0x00000001,
                ctypes.byref(verified_owner),
                None,
                None,
                None,
                ctypes.byref(verified_descriptor),
            )
            if code:
                raise OSError(code, "could not verify private file owner")
            if not security.EqualSid(user_sid, verified_owner):
                raise PermissionError("private data file must belong to the current Windows user")
        finally:
            if verified_descriptor.value:
                kernel.LocalFree(verified_descriptor)
    finally:
        if descriptor.value:
            kernel.LocalFree(descriptor)
        kernel.CloseHandle(token)
