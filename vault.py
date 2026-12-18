"""Project-scoped credentials. The panel can write to the OS vault, never to a project file."""
import base64
import ctypes as ct
import hashlib
import os
from pathlib import Path
import secrets
import sys
import time
from urllib.parse import urlencode

GOOGLE = {"gsc": "webmasters.readonly", "ga4": "analytics.readonly"}
PENDING = {}


def env_name(slug, name):
    return "OP_" + slug.upper().replace("-", "_") + "_" + name


def service(slug):
    home = Path(os.environ.get("OP_HOME", "~/.omega-point/marketing")).expanduser().resolve()
    return "systems.omegapoint.marketing." + hashlib.sha256(str(home).encode()).hexdigest()[:16] + "." + slug


def backend():
    if os.environ.get("OP_VAULT") == "env":
        return None
    if sys.platform == "darwin":
        return "macOS Keychain"
    try:
        import keyring
        k = keyring.get_keyring()
        if type(k).__module__ in ("keyring.backends.Windows", "keyring.backends.SecretService",
                                  "keyring.backends.kwallet"):
            return "System keyring"
    except Exception:
        pass
    return None


def _mac(service_id, name, value):
    # Avoid exposing a secret in shell arguments or a subprocess environment.
    lib = ct.CDLL("/System/Library/Frameworks/Security.framework/Security")
    cf = ct.CDLL("/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation")
    key, account = service_id.encode(), name.encode()
    identity = (None, len(key), key, len(account), account)
    size, data, item = ct.c_uint32(), ct.c_void_p(), ct.c_void_p()
    status = lib.SecKeychainFindGenericPassword(*identity, ct.byref(size), ct.byref(data), ct.byref(item))
    try:
        if status not in (0, -25300):
            raise ValueError("Keychain is locked or access was denied.")
        if value is None:
            return ct.string_at(data, size.value).decode() if not status else None
        if value == "":
            status = lib.SecKeychainItemDelete(item) if item.value else 0
        else:
            raw = value.encode()
            if item.value:
                status = lib.SecKeychainItemModifyAttributesAndData(item, None, len(raw), raw)
            else:
                status = lib.SecKeychainAddGenericPassword(*identity, len(raw), raw, None)
        if status:
            raise ValueError("Keychain update failed.")
    finally:
        if data.value:
            lib.SecKeychainItemFreeContent(None, data)
        if item.value:
            cf.CFRelease(item)


def entry(slug, name, value=None):
    mode = backend()
    if mode == "macOS Keychain":
        return _mac(service(slug), name, value)
    if mode:
        import keyring
        try:
            if value is None:
                return keyring.get_password(service(slug), name)
            if value:
                return keyring.set_password(service(slug), name, value)
            if keyring.get_password(service(slug), name):
                keyring.delete_password(service(slug), name)
            return
        except Exception:
            raise ValueError("Unlock the system keyring and try again.") from None
    if value is not None:
        raise ValueError("Set the project environment variable before starting the panel.")


def get(slug, name):
    return os.environ.get(env_name(slug, name)) or entry(slug, name)


def credential(slug, name):
    value = get(slug, name)
    if not value:
        raise ValueError(f"Set {env_name(slug, name)} outside the project")
    return value


def begin(slug, provider, client, redirect):
    if provider not in GOOGLE or not backend():
        raise ValueError("Google sign-in requires an OS vault. A read-only access token also works.")
    app = client["installed"]
    cid, secret = app["client_id"], app["client_secret"]
    if not cid.endswith(".apps.googleusercontent.com") or not secret:
        raise ValueError("Choose a Google desktop OAuth client file.")
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    now = time.monotonic()
    for key in list(PENDING):
        if PENDING[key][0] < now or PENDING[key][1:3] == (slug, provider):
            del PENDING[key]
    PENDING[state] = (now + 600, slug, provider, cid, secret, verifier, redirect)
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(dict(
        client_id=cid, redirect_uri=redirect, response_type="code", state=state, access_type="offline",
        prompt="consent select_account", code_challenge=challenge, code_challenge_method="S256",
        scope="https://www.googleapis.com/auth/" + GOOGLE[provider]))


def exchange(**fields):
    from providers import request_json
    return request_json("https://oauth2.googleapis.com/token", urlencode(fields).encode(),
                        {"Content-Type": "application/x-www-form-urlencoded"})


def finish(state, code):
    attempt = PENDING.pop(state, None)
    if not attempt or not code or time.monotonic() > attempt[0]:
        raise ValueError("Google sign-in was cancelled or expired.")
    _, slug, provider, cid, secret, verifier, redirect = attempt
    token = exchange(client_id=cid, client_secret=secret, code=code, code_verifier=verifier,
                     grant_type="authorization_code", redirect_uri=redirect)
    if not token.get("refresh_token"):
        raise ValueError("Google did not issue a refresh token. Reconnect to grant offline access.")
    import json
    entry(slug, provider.upper()+"_OAUTH", json.dumps([cid, secret, token["refresh_token"]]))
    entry(slug, provider.upper()+"_TOKEN", "")


def google_token(slug, name):
    import json
    direct = get(slug, name)
    if direct:
        return direct
    saved = entry(slug, name.replace("_TOKEN", "_OAUTH"))
    if not saved:
        return credential(slug, name)
    cid, secret, refresh = json.loads(saved)
    return exchange(client_id=cid, client_secret=secret, refresh_token=refresh,
                    grant_type="refresh_token")["access_token"]
