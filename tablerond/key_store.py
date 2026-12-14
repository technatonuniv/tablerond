"""Opt-in OS protection for API credentials. Never write plaintext or pass a secret on a command line."""
from __future__ import annotations

import base64
import ctypes as c
import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
from pathlib import Path

from . import config
from .catalog import ENDPOINTS

_SERVICE = "Tablerond API"
_TOOL = "/usr/bin/secret-tool"
_KEY = re.compile(rb"[!-~]{8,8192}")


class Unavailable(ValueError):
    """Report only a fixed error to the browser. Native failures may contain sensitive details."""

    def __init__(self):
        super().__init__("apiStoreError")


def backend() -> str:
    if config.CFG.get("demo"):
        return ""
    if sys.platform == "win32":
        return "dpapi"
    if sys.platform == "darwin":
        return "keychain"
    if sys.platform.startswith("linux") and os.access(_TOOL, os.X_OK) and Path(_TOOL).is_file():
        return "secret-service"
    return ""


def _binding(p: dict) -> bytes:
    # Bind to this installation and actual destination. A moved or retargeted record cannot unlock a key.
    endpoint = ENDPOINTS[p["provider"]]
    if config.CFG.get("demo") or endpoint.local:
        raise Unavailable()
    fields = ["Tablerond/API/1", os.path.normcase(str(config.storage().resolve())), p["id"],
              p["provider"], p["model"], p["resource"], endpoint.address(p)]
    return hashlib.sha256(json.dumps(fields, separators=(",", ":")).encode()).digest()


def _dpapi(raw: bytes, binding: bytes, *, decrypt: bool) -> bytes:
    class Blob(c.Structure):
        _fields_ = [("size", c.c_uint32), ("data", c.c_void_p)]

    # Load only system DLLs. No LOCAL_MACHINE flag: use the calling Windows user's DPAPI scope.
    crypt = c.WinDLL("crypt32.dll", winmode=0x800)
    free = c.WinDLL("kernel32.dll", winmode=0x800).LocalFree
    free.argtypes, free.restype = [c.c_void_p], c.c_void_p
    fn = crypt.CryptUnprotectData if decrypt else crypt.CryptProtectData
    ptr = c.POINTER(Blob)
    fn.argtypes = [ptr, c.c_void_p, ptr, c.c_void_p, c.c_void_p, c.c_uint32, ptr]
    fn.restype = c.c_int
    buf = c.create_string_buffer(raw)
    entropy = c.create_string_buffer(binding)
    source = Blob(len(raw), c.addressof(buf))
    extra = Blob(len(binding), c.addressof(entropy))
    result = Blob()
    try:
        # CRYPTPROTECT_UI_FORBIDDEN makes unavailable credentials fail closed on unattended launch.
        if not fn(c.byref(source), None, c.byref(extra), None, None, 1, c.byref(result)):
            raise Unavailable()
        if not result.data or not 0 < result.size <= 16384:
            raise Unavailable()
        return c.string_at(result.data, result.size)
    finally:
        c.memset(buf, 0, len(raw))
        if result.data:
            c.memset(result.data, 0, result.size)
            free(result.data)


def _keychain(op: str, account: str, raw: bytes) -> bytes:
    """Use Security.framework directly. The security CLI's password argument would be visible to peers."""
    core = c.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    security = c.CDLL("/System/Library/Frameworks/Security.framework/Security")
    ref, size = c.c_void_p, c.c_long

    def symbol(name):
        return ref.in_dll(security, name)

    def bind(lib, name, returns, *args):
        fn = getattr(lib, name)
        fn.argtypes, fn.restype = list(args), returns
        return fn

    release = bind(core, "CFRelease", None, ref)
    put = bind(core, "CFDictionarySetValue", None, ref, ref, ref)
    string = bind(core, "CFStringCreateWithCString", ref, ref, c.c_char_p, c.c_uint32)
    # NULL callbacks borrow the keys and values. Keep all owned references alive through the SecItem call.
    owned = []

    def own(value):
        if not value:
            raise Unavailable()
        owned.append(value)
        return value

    try:
        query = own(bind(core, "CFDictionaryCreateMutable", ref, ref, size, ref, ref)(None, 0, None, None))
        put(query, symbol("kSecClass"), symbol("kSecClassGenericPassword"))
        for attr, text in (("kSecAttrService", _SERVICE), ("kSecAttrAccount", account)):
            put(query, symbol(attr), own(string(None, text.encode(), 0x08000100)))  # UTF-8
        if op == "store":
            data = own(bind(core, "CFDataCreate", ref, ref, c.c_char_p, size)(None, raw, len(raw)))
            put(query, symbol("kSecValueData"), data)
            status = bind(security, "SecItemAdd", c.c_int32, ref, ref)(query, None)
        elif op == "clear":
            status = bind(security, "SecItemDelete", c.c_int32, ref)(query)
            if status == -25300:  # errSecItemNotFound
                return b""
        else:
            put(query, symbol("kSecReturnData"), ref.in_dll(core, "kCFBooleanTrue"))
            result = ref()
            status = bind(security, "SecItemCopyMatching", c.c_int32, ref, c.POINTER(ref))(query, c.byref(result))
            if not status:
                data = own(result.value)
                length = bind(core, "CFDataGetLength", size, ref)(data)
                if not 0 < length <= 8192:
                    raise Unavailable()
                return c.string_at(bind(core, "CFDataGetBytePtr", ref, ref)(data), length)
        if status:
            raise Unavailable()
        return b""
    finally:
        for obj in owned:
            release(obj)


def _external(kind: str, op: str, binding: bytes, nonce: str, raw: bytes = b"") -> bytes:
    account = hashlib.sha256(binding + bytes.fromhex(nonce)).hexdigest()
    if kind == "keychain":
        return _keychain(op, account, raw)
    if kind != "secret-service":
        raise Unavailable()
    args = [_TOOL, op]
    if op == "store":
        args += ["--label", _SERVICE]
    args += ["application", "Tablerond", "profile", account]
    result = subprocess.run(args, input=raw, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                            timeout=15, cwd="/", check=False)
    if result.returncode:
        raise Unavailable()
    return result.stdout


def protect(p: dict, key: str) -> str:
    try:
        kind, binding, raw = backend(), _binding(p), key.encode("ascii")
        if not kind or not _KEY.fullmatch(raw):
            raise Unavailable()
        if kind == "dpapi":
            payload = base64.b64encode(_dpapi(raw, binding, decrypt=False)).decode("ascii")
        else:
            # Fresh slots let a failed registry write roll back without overwriting the old credential.
            payload = secrets.token_hex(16)
            _external(kind, "store", binding, payload, raw)
        return kind + ":" + payload
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError, c.ArgumentError):
        raise Unavailable() from None


def restore(p: dict) -> str:
    try:
        kind, _, payload = p["vault"].partition(":")
        if not kind or kind != backend():
            raise Unavailable()
        binding = _binding(p)
        if kind == "dpapi":
            raw = _dpapi(base64.b64decode(payload, validate=True), binding, decrypt=True)
        elif re.fullmatch(r"[a-f0-9]{32}", payload):
            raw = _external(kind, "lookup", binding, payload)
        else:
            raise Unavailable()
        if not _KEY.fullmatch(raw):
            raise Unavailable()
        return raw.decode("ascii")
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError, c.ArgumentError):
        raise Unavailable() from None


def discard(p: dict) -> bool:
    """DPAPI ciphertext disappears with its registry entry. Never claim an external delete on failure."""
    kind, _, payload = p.get("vault", "").partition(":")
    if not kind or kind == "dpapi":
        return True
    if kind != backend() or not re.fullmatch(r"[a-f0-9]{32}", payload):
        return False
    try:
        _external(kind, "clear", _binding(p), payload)
        return True
    except (OSError, ValueError, AttributeError, subprocess.SubprocessError, c.ArgumentError):
        return False
