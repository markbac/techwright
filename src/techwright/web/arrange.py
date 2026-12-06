"""Arranging the views of a workspace in the browser: Structurizr Local, started by the server and shown under it.

Each workspace gets a Local of its own, one at a time, started for whoever asks and stopped when nobody has used
it for a while. Local only ever answers the server: when the server runs in a container (techwright web's
Compose stack), Local joins the server's own engine network and is reached by its name; otherwise it is
published on a free port of 127.0.0.1. Nothing is published to the network either way, and the browser only
ever talks to the server, under ``/c4/<key>/``.

Local's pages name their own addresses from the root (``/static/...``, ``/workspace/1/...``, ``/api``), so the
pages and scripts it sends are passed on with those addresses moved under ``/c4/<key>``.

The key is a random token made when the session starts, and it is what lets a request through: Local's pages
run in a sandbox of their own (an opaque origin, as the live preview does), so they never act as this site with
the user's sign-in, and their requests carry no cookie. Only someone the server gave the token to, by starting
the session for them, can reach that Local, and only until it stops.

Local saves layouts to ``workspace.json`` beside the DSL. When that file changes, it is recorded as an edit by
the user who arranged it, and so committed in their name as any other change from outside the editor.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import re
import secrets
import socket
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

IDLE = 15 * 60  # seconds without a request before a Local is stopped
SWEEP = 5  # seconds between looks for saved layouts and idle Locals
PREFIX = "techwright-c4-"  # container names: techwright-c4-<key>
_ROOTED = re.compile(r"""(?<=["'(=])/(static|workspace|api)(?=[/"'?#)]|$)""")
_HOME = re.compile(r"""(href|action)=(["'])/\2""")
_TEXT = ("text/html", "javascript", "text/css")  # rewritten; the workspace JSON Local sends and takes is not
_HOP = {"connection", "keep-alive", "transfer-encoding", "te", "trailer", "upgrade", "proxy-authorization",
        "proxy-authenticate", "content-length", "content-encoding", "host"}  # fmt: skip


SANDBOX = "sandbox allow-scripts allow-forms allow-popups allow-modals allow-downloads"
CORS = {"Access-Control-Allow-Origin": "*", "Access-Control-Allow-Methods": "GET, POST, PUT, DELETE, OPTIONS",
        "Access-Control-Allow-Headers": "*", "Access-Control-Max-Age": "600"}  # fmt: skip


def name_of(file: Path) -> str:
    """The container name of a workspace's Local: one per workspace, the same across restarts of the server."""
    return PREFIX + hashlib.sha1(str(Path(file).resolve()).encode()).hexdigest()[:12]


_JOINED = re.compile(r"""\+\s*["']$""")  # a string added to another: `apiUrl + "/workspace/"`

# Local's pages run in a sandbox (an opaque origin), where reading cookies or storage throws. They only keep
# preferences there, so they get stand-ins that last as long as the page does.
_SHIM = """<script{nonce}>(function () {{
  function memory() {{ var d = {{}}; return {{ getItem: function (k) {{ return k in d ? d[k] : null; }},
    setItem: function (k, v) {{ d[k] = String(v); }}, removeItem: function (k) {{ delete d[k]; }},
    clear: function () {{ d = {{}}; }}, key: function (i) {{ return Object.keys(d)[i] || null; }},
    get length() {{ return Object.keys(d).length; }} }}; }}
  ["localStorage", "sessionStorage"].forEach(function (n) {{
    try {{ window[n]; }} catch (e) {{ Object.defineProperty(window, n, {{ value: memory(), configurable: true }}); }}
  }});
  try {{ document.cookie; }} catch (e) {{
    Object.defineProperty(document, "cookie", {{ get: function () {{ return ""; }}, set: function () {{}}, configurable: true }});
  }}
}})();</script>"""
_NONCE = re.compile(r"""<script[^>]*\snonce=["']([^"']+)["']""")


def rewrite(body: str, base: str) -> str:
    """A page or script of Local with its root addresses moved under ``base`` (``/c4/<key>``). A string added to
    another (``apiUrl + "/workspace/"``) is left: what it is added to already has the base."""

    def moved(m: re.Match) -> str:
        return m.group(0) if _JOINED.search(body, max(0, m.start() - 8), m.start()) else base + m.group(0)

    body = _ROOTED.sub(moved, body)
    return _HOME.sub(lambda m: f"{m.group(1)}={m.group(2)}{base}/workspace/1/diagrams{m.group(2)}", body)


def shimmed(page: str) -> str:
    """A page of Local with the stand-ins for cookies and storage first in its head, under the page's own nonce."""
    nonce = _NONCE.search(page)
    script = _SHIM.format(nonce=f' nonce="{nonce.group(1)}"' if nonce else "")
    head = re.search(r"<head[^>]*>", page, re.IGNORECASE)
    return page[: head.end()] + script + page[head.end() :] if head else script + page


@dataclass
class Session:
    key: str
    file: Path  # the workspace's .dsl or workspace.json
    user: object  # who arranges it: their name goes on the commits of the layouts
    base: str  # where Local answers, as the server reaches it
    stack: object
    kept: bool  # whether layouts saved in Local are kept in the project (the file is workspace.dsl or .json)
    used: float = field(default_factory=time.monotonic)
    layout: float | None = None  # workspace.json's modification time when last seen

    @property
    def layout_file(self) -> Path:
        return self.file.parent / "workspace.json"

    def public(self) -> dict:
        return {"key": self.key, "url": f"/c4/{self.key}/workspace/1/diagrams", "kept": self.kept,
                "user": getattr(self.user, "name", None)}  # fmt: skip


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def own_network(runtime) -> str | None:
    """The engine network of the container this server runs in, or None when it is not in a container."""
    if not Path("/.dockerenv").exists():
        return None
    found = runtime.engine(["inspect", "--format", "{{json .NetworkSettings.Networks}}", socket.gethostname()],
                           check=False)  # fmt: skip
    if found.returncode != 0:
        return None
    with contextlib.suppress(ValueError, AttributeError):
        names = list(json.loads(found.stdout or "{}"))
        return next((n for n in names if n not in ("host", "none")), None)
    return None


class Arranger:
    def __init__(
        self,
        runtime: Callable,
        on_layout: Callable[[Path, object], None],
        *,
        image: Callable[[Path], str] | None = None,
        idle: float = IDLE,
        stack_class=None,
    ) -> None:
        """``runtime()`` gives the container engine; ``on_layout(file, user)`` hears of a saved layout;
        ``image(project)`` names the Structurizr image for a project (its ``c4.image`` and lock)."""
        self.runtime = runtime
        self.on_layout = on_layout
        self.image = image
        self.idle = idle
        self.sessions: dict[str, Session] = {}
        self.lock = threading.Lock()
        self.starting: dict[str, threading.Event] = {}
        if stack_class is None:
            from techwright.c4.stack import Stack

            stack_class = Stack
        self.stack_class = stack_class

    # --- starting and stopping ----------------------------------------------------------------------------

    def start(self, file: Path, user) -> Session:
        """Local for a workspace, started if it is not running; it now arranges for ``user``."""
        from techwright.c4.stack import SERVER_PORT
        from techwright.hub.git import exclude

        file = Path(file).resolve()
        while True:
            with self.lock:
                session = self.of_file(file)
                if session is not None:
                    session.user, session.used = user, time.monotonic()
                    return session
                waiting = self.starting.get(file)
                if waiting is None:
                    self.starting[file] = threading.Event()
                    break
            waiting.wait(timeout=600)  # someone else is starting it: use theirs
        try:
            runtime = self.runtime()
            network = own_network(runtime)
            name = name_of(file)
            key = secrets.token_urlsafe(24)
            if network:
                port, base = None, f"http://{name}:{SERVER_PORT}"
            else:
                port = _free_port()
                base = f"http://127.0.0.1:{port}"

            def ready() -> bool:
                try:
                    with urllib.request.urlopen(base + "/workspace/1/diagrams", timeout=5) as answer:
                        return answer.status < 400
                except (OSError, urllib.error.URLError):
                    return False

            options = {"image": self.image(file)} if self.image else {}
            stack = self.stack_class(runtime, file, port=port, live=True, name=name, ready=ready,
                                     **({"network": network} if network else {}), **options)  # fmt: skip
            with contextlib.suppress(Exception):
                exclude(file.parent, ".structurizr/")  # Local's own cache, never part of the project
            stack.up()
            kept = file.name in ("workspace.dsl", "workspace.json")
            session = Session(key, file, user, base, stack, kept)
            if session.layout_file.is_file():
                session.layout = session.layout_file.stat().st_mtime
            with self.lock:
                self.sessions[key] = session
            logger.info("Structurizr Local arranges %s for %s", file, getattr(user, "name", "?"))
            return session
        finally:
            with self.lock:
                self.starting.pop(file).set()

    def stop(self, key: str) -> bool:
        with self.lock:
            session = self.sessions.pop(key, None)
        if session is None:
            return False
        self._look(session)  # a layout saved just before it stops is still recorded
        try:
            session.stack.down()
        except Exception:  # stopping is best effort: the container is named, so the next start replaces it
            logger.exception("Stopping Structurizr Local for %s failed", session.file)
        return True

    def get(self, key: str) -> Session | None:
        with self.lock:
            return self.sessions.get(key)

    def of_file(self, file: Path) -> Session | None:
        file = Path(file).resolve()
        return next((s for s in list(self.sessions.values()) if s.file == file), None)

    def close(self) -> None:
        for key in list(self.sessions):
            self.stop(key)

    # --- watching ---------------------------------------------------------------------------------------------

    def _look(self, session: Session) -> None:
        """Record a layout Local saved since the last look."""
        try:
            stamp = session.layout_file.stat().st_mtime
        except OSError:
            return
        if stamp != session.layout:
            session.layout = stamp
            try:
                self.on_layout(session.layout_file, session.user)
            except Exception:
                logger.exception("Recording the layout of %s failed", session.file)

    def sweep(self) -> None:
        now = time.monotonic()
        for session in list(self.sessions.values()):
            self._look(session)
            if now - session.used > self.idle:
                logger.info("Structurizr Local for %s was idle, so it stops", session.file)
                self.stop(session.key)

    def run(self, stop: threading.Event) -> None:
        while not stop.wait(SWEEP):
            with contextlib.suppress(Exception):
                self.sweep()

    # --- passing requests on ----------------------------------------------------------------------------------

    def forward(self, session: Session, method: str, path: str, query: str, headers: dict, body: bytes):
        """Send a request on to Local. Returns (status, headers, body), with Local's addresses moved under the key."""
        session.used = time.monotonic()
        url = f"{session.base}/{path.lstrip('/')}" + (f"?{query}" if query else "")
        sent = {
            k: v
            for k, v in headers.items()
            if k.lower() not in _HOP and k.lower() not in ("cookie", "origin", "referer")
        }
        sent["Host"] = "localhost"  # Local answers requests for localhost
        sent["Accept-Encoding"] = "identity"  # so its pages can be rewritten
        request = urllib.request.Request(url, data=body or None, method=method, headers=sent)
        try:
            with urllib.request.urlopen(request, timeout=120) as answer:
                status, got, data = answer.status, dict(answer.headers.items()), answer.read()
        except urllib.error.HTTPError as error:
            status, got, data = error.code, dict(error.headers.items()), error.read()
        except (OSError, urllib.error.URLError) as error:
            return 502, {"Content-Type": "text/plain"}, f"Structurizr Local did not answer: {error}".encode()
        kind = got.get("Content-Type", "") or got.get("content-type", "")
        base = f"/c4/{session.key}"
        if any(t in kind for t in _TEXT):
            text = rewrite(data.decode("utf-8", "replace"), base)
            data = (shimmed(text) if "text/html" in kind else text).encode("utf-8")
        location = got.get("Location") or got.get("location")
        headers_out = {k: v for k, v in got.items() if k.lower() not in _HOP and k.lower() != "location"}
        if location:
            headers_out["Location"] = re.sub(r"^(https?://[^/]+)?/", base + "/", location, count=1)
        return status, headers_out, data


def project_image(file: Path) -> str:
    """The Structurizr image a workspace's project names (``c4.image``, pinned by its lock), else the default."""
    from techwright.c4.lock import resolve_image
    from techwright.config import ConfigError, find_config, load_config

    config = find_config(Path(file).parent)
    if config is None:
        from techwright.c4.stack import SERVER_IMAGE

        return SERVER_IMAGE
    try:
        project = load_config(config)
    except ConfigError:
        from techwright.c4.stack import SERVER_IMAGE

        return SERVER_IMAGE
    return resolve_image(project.c4.image, project.root)
