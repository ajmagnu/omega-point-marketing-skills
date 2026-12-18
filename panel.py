"""Private local browser interface. Binds only to IPv4 loopback."""
import csv
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import re
import secrets
from threading import Lock
from urllib.parse import parse_qs, urlsplit
import webbrowser

import integrations as api
import ops
import vault

LOCK = Lock()
STATIC = {"/": ("index.html", "text/html"), "/app.js": ("app.js", "text/javascript"),
          "/style.css": ("style.css", "text/css")}


def projects():
    home = ops.home_dir()
    if not home.exists():
        return []
    return sorted(p.name for p in home.iterdir()
                  if re.fullmatch("[a-z][a-z0-9-]{0,62}", p.name) and not p.is_symlink()
                  and (p / "project.json").is_file())


def revision(project):
    return hashlib.sha256(ops.inside(project, "project.json").read_bytes()
                          + ops.inside(project, "brief.md").read_bytes()).hexdigest()


def dispatch(data, origin):
    action = data["action"]
    if action == "boot":
        return dict(projects=projects(), catalog=api.catalog(), vendors=api.VENDORS, fields=api.FIELDS,
                    paid=sorted(api.PAID), vault=vault.backend(), presets=api.PRESETS)
    slug = data["project"]
    if action == "create":
        api.setup(slug, data, True)
        return {"project": slug}
    project, cfg = api.load(slug)
    rev = revision(project)
    if action == "state":
        return dict(api.state(slug), revision=rev)
    if action == "preview":
        return api.preview(slug, data["id"])
    if action == "keys":
        return api.secrets_for(slug, data["vendor"])
    if data.get("revision") != rev:
        raise ValueError("This project changed. Reload the page to review the latest settings.")
    if action == "settings":
        api.setup(slug, data)
    elif action == "configure":
        api.configure(slug, data["kind"], data)
    elif action in ("store", "forget"):
        api.change_keys(slug, data["vendor"], data.get("values", {}), action == "forget")
    elif action == "google":
        return dict(url=vault.begin(slug, data["vendor"], data["client"], origin + "/oauth"))
    elif action == "run":
        return api.execute(slug, data["kind"], data)
    elif action == "job":
        return dict(path=str(ops.start_job(project, data["skill"], data["goal"])))
    else:
        raise ValueError("Unknown action.")
    return dict(revision=revision(project))


def complete(params):
    state = params.get("state", [""])[0]
    pending = vault.PENDING.get(state)
    vault.finish(state, params.get("code", [""])[0])
    _, slug, vendor, *_ = pending
    project, cfg = api.load(slug)
    for r in cfg["routes"].values():
        if r["provider"] == vendor:
            r["changed"] = api.now()
    api.save(project, cfg)


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass  # OAuth callback and input data stay out of logs.

    def reply(self, code, payload, mime="application/json"):
        body = payload if isinstance(payload, bytes) else api.encode(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", mime+"; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def valid_host(self):
        return self.headers.get("Host") == self.server.host

    def do_GET(self):
        if not self.valid_host():
            return self.reply(403, {})
        if self.path in STATIC:
            file, mime = STATIC[self.path]
            return self.reply(200, (ops.ROOT / "panel" / file).read_bytes(), mime)
        if self.path.startswith("/oauth?"):
            try:
                with LOCK:
                    complete(parse_qs(urlsplit(self.path).query))
                self.reply(200, b"Connected. Close this tab and return to the project.", "text/plain")
            except Exception:
                self.reply(400, b"Sign-in incomplete. Check the desktop OAuth client and try again.", "text/plain")
            return
        self.reply(404, {})

    def do_POST(self):
        if (self.path != "/api" or not self.valid_host() or self.headers.get("Origin") != self.server.origin
                or self.headers.get_content_type() != "application/json" or
                not secrets.compare_digest(self.headers.get("X-Session", "").encode(), self.server.token.encode())):
            return self.reply(403, {"error": "Reopen the panel from the launcher."})
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 12 * 1024 * 1024:
                raise ValueError("Choose a file under 10 MB.")
            data = json.loads(self.rfile.read(size))
            with LOCK:
                result = dispatch(data, self.server.origin)
        except FileExistsError:
            return self.reply(409, {"error": "This project ID already exists."})
        except (ValueError, csv.Error) as e:
            return self.reply(400, {"error": str(e)[:240]})
        except Exception:
            return self.reply(400, {"error": "Check the input format, account permissions and workspace access."})
        self.reply(200, result)


def serve(port=0, launch=True):
    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        server.host = f"127.0.0.1:{server.server_port}"
        server.origin = "http://" + server.host
        server.token = secrets.token_urlsafe(32)
        url = server.origin + "/#" + server.token
        print("Open this private link in your browser. Keep this terminal open. Ctrl+C stops the panel.",
              url, sep="\n", flush=True)
        if launch:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
