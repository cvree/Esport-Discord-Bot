"""Windows Credential Manager adapter. Tokens never travel via command arguments."""

import argparse
import ctypes as ct
from ctypes import wintypes as w
from getpass import GetPassWarning, getpass
import re
import sys
import warnings

TARGET = "CSUCI-Esports-2027/{}"
BUILDER_ID = "1582190403208216689"
TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{4,}\.[A-Za-z0-9_-]{12,}")
INSTAGRAM_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_.~-]{20,2048}")
CREDENTIAL_KINDS = {"builder": TOKEN_PATTERN, "dolphin": TOKEN_PATTERN, "instagram": INSTAGRAM_TOKEN_PATTERN,
                    "instagram-unified": INSTAGRAM_TOKEN_PATTERN}


class Credential(ct.Structure):
    _fields_ = [
        ("flags", w.DWORD), ("type", w.DWORD), ("target", w.LPWSTR),
        ("comment", w.LPWSTR), ("modified", w.FILETIME), ("size", w.DWORD),
        ("blob", ct.POINTER(ct.c_ubyte)), ("persist", w.DWORD),
        ("attributes_count", w.DWORD), ("attributes", ct.c_void_p),
        ("alias", w.LPWSTR), ("username", w.LPWSTR),
    ]


def windows_api():
    if sys.platform != "win32":
        raise RuntimeError("Use Windows Credential Manager on the project Windows host.")
    api = ct.WinDLL("Advapi32.dll", use_last_error=True)
    api.CredReadW.argtypes = (w.LPCWSTR, w.DWORD, w.DWORD, ct.POINTER(ct.POINTER(Credential)))
    api.CredWriteW.argtypes = (ct.POINTER(Credential), w.DWORD)
    api.CredDeleteW.argtypes = (w.LPCWSTR, w.DWORD, w.DWORD)
    api.CredFree.argtypes = (ct.c_void_p,)
    api.CredFree.restype = None
    return api


def load_token(kind, *, missing_ok=False):
    api = windows_api()
    result = ct.POINTER(Credential)()
    if not api.CredReadW(TARGET.format(kind), 1, 0, ct.byref(result)):
        if missing_ok and ct.get_last_error() == 1168:
            return None
        raise RuntimeError("Credential unavailable. Run SETUP_CREDENTIALS.bat for " + kind + ".")
    try:
        return ct.string_at(result.contents.blob, result.contents.size).decode("ascii")
    finally:
        api.CredFree(result)


def prompt_token(kind):
    if not sys.stdin.isatty():
        raise RuntimeError("Open the launcher directly from File Explorer or Windows Terminal.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        label = "Instagram access token" if kind.startswith("instagram") else f"{kind.upper()} bot token"
        token = getpass(f"Paste {label} (hidden), then press Enter: ").strip()
    if not CREDENTIAL_KINDS[kind].fullmatch(token):
        raise RuntimeError(f"Input did not match the expected {label} format.")
    return token


def save_token(kind, token):
    if kind not in CREDENTIAL_KINDS or not CREDENTIAL_KINDS[kind].fullmatch(token):
        raise RuntimeError("Cannot save a credential with an invalid name or token format.")
    api = windows_api()
    buf = ct.create_string_buffer(token.encode("ascii"))
    credential = Credential(type=1, target=TARGET.format(kind), size=len(token),
                            blob=ct.cast(buf, ct.POINTER(ct.c_ubyte)),
                            persist=2, username=kind)
    try:
        if not api.CredWriteW(ct.byref(credential), 0):
            raise RuntimeError("Windows could not save the credential.")
    finally:
        ct.memset(buf, 0, len(buf))
    print("Saved in Windows Credential Manager for your Windows account.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", choices=CREDENTIAL_KINDS, default="builder", nargs="?")
    parser.add_argument("--remove", action="store_true")
    args = parser.parse_args()
    if args.remove:
        api = windows_api()
        if not api.CredDeleteW(TARGET.format(args.kind), 1, 0) and ct.get_last_error() != 1168:
            raise RuntimeError("Windows could not remove the credential.")
        print("Local credential removed.")
        return
    if args.kind == "builder":
        print("CSUCI Server Builder application " + BUILDER_ID)
    save_token(args.kind, prompt_token(args.kind))


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, GetPassWarning, EOFError, KeyboardInterrupt) as error:
        print(str(error) or "Credential setup canceled.", file=sys.stderr)
        raise SystemExit(1) from None
