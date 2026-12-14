"""``techwright web``: serve the web page of techwright for a workspace folder, and manage its users."""

from __future__ import annotations

import argparse
import getpass
import importlib
import importlib.metadata
import json
import logging
import os
import re
import secrets
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

logger = logging.getLogger(__name__)


def web_requirements() -> list[str]:
    """The packages of techwright's ``web`` extra that are not installed, as pip takes them: fastapi>=0.165.0."""
    try:
        listed = importlib.metadata.requires("techwright") or []
    except importlib.metadata.PackageNotFoundError:
        return []
    missing = []
    for line in listed:
        spec, _, marker = line.partition(";")
        if not re.search(r"""extra\s*==\s*["']web["']""", marker):
            continue
        name = re.match(r"[A-Za-z0-9._-]+", spec.strip())[0]
        try:
            importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            missing.append(spec.strip())
    return missing


def install_web_packages(error: ImportError) -> bool:
    """Install the web extra's missing packages into this Python. In a virtual environment, such as the .venv of
    update.ps1, that is techwright's own, so it goes ahead; in a shared Python it asks first, or says what to run.
    True when they are installed now."""
    missing = web_requirements()
    if not missing:
        logger.error(f"techwright web cannot start: {error}")
        return False
    command = [sys.executable, "-m", "pip", "install", "--disable-pip-version-check", *missing]
    shown = " ".join(f'"{part}"' if " " in part or ">" in part else part for part in command)
    names = ", ".join(re.match(r"[A-Za-z0-9._-]+", spec)[0] for spec in missing)
    own = sys.prefix != sys.base_prefix  # a virtual environment
    if not own:
        if not sys.stdin.isatty():
            logger.error(f"techwright web needs packages that are not installed ({names}). Install them with: {shown}")
            return False
        answer = input(f"techwright web needs {names}, which {sys.executable} does not have. Install them? [Y/n] ")
        if answer.strip().lower() not in ("", "y", "yes"):
            logger.error(f"Not installed. Install them yourself with: {shown}")
            return False
    logger.info(f"Installing what techwright web needs into {sys.prefix}: {names}")
    if subprocess.run(command).returncode != 0:
        logger.error(f"pip could not install them. Read pip's message above, then run: {shown}")
        return False
    return True


LOCAL = ("127.0.0.1", "localhost", "::1")

EXAMPLES = """examples:
  techwright web                                   serve ./workspace on http://127.0.0.1:8888, for you alone
  techwright web user add alice --admin            an account, so the server can be shared
  techwright web --root /srv/techwright/workspace --host 0.0.0.0
  techwright web --root C:\\Work\\Docs --background  in the background, with no terminal to keep open
  techwright web stop --root C:\\Work\\Docs          stop the server of that workspace

With no accounts, the server is in single-user mode: you are its one user, named by git config, and it
only listens on this computer. Add an account (`techwright web user add`) to share it; then everyone signs
in, with a password or with GitHub through the server's GitHub App.

Each folder of the workspace is a project. Keep the server on your own network: it runs techwright on
whatever is uploaded.

The settings can also come from TECHWRIGHT_WEB_ROOT, TECHWRIGHT_WEB_HOST, TECHWRIGHT_WEB_PORT,
TECHWRIGHT_WEB_WORKERS, TECHWRIGHT_WEB_TIMEOUT, TECHWRIGHT_WEB_DEFAULT_ROLE, TECHWRIGHT_WEB_URL and
TECHWRIGHT_WEB_NTFY_URL. GitHub sign-in needs TECHWRIGHT_WEB_GITHUB_CLIENT_ID and
TECHWRIGHT_WEB_GITHUB_CLIENT_SECRET. TECHWRIGHT_WEB_PASSWORD, when there is no account yet, makes an
admin account named admin with that password."""

USER_EXAMPLES = """examples:
  techwright web user add alice --name "Alice Smith" --email alice@example.com --admin
  techwright web user add bob --github             bob signs in with GitHub, as the GitHub user bob
  techwright web user list
  techwright web user password alice
  techwright web user remove bob"""


def run_web(argv: list[str]) -> int:
    if argv and argv[0] == "user":
        return run_user(argv[1:])
    if argv and argv[0] == "backup":
        return run_backup(argv[1:])
    if argv and argv[0] == "stop":
        return run_stop(argv[1:])
    parser = argparse.ArgumentParser(
        prog="techwright web",
        description="Serve techwright in the browser: explore, edit, preview, convert, build and lint projects",
        epilog=EXAMPLES,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    env = os.environ.get
    parser.add_argument("--root", default=env("TECHWRIGHT_WEB_ROOT", "workspace"), help="The workspace folder")
    parser.add_argument("--host", default=env("TECHWRIGHT_WEB_HOST", "127.0.0.1"),
                        help="The address to listen on; 0.0.0.0 for every one (default: this computer only)")  # fmt: skip
    parser.add_argument("--port", type=int, default=int(env("TECHWRIGHT_WEB_PORT", "8888")))
    parser.add_argument("--workers", type=int, default=int(env("TECHWRIGHT_WEB_WORKERS", "1")),
                        help="Jobs that run at the same time (default: 1)")  # fmt: skip
    parser.add_argument("--timeout", type=float, default=float(env("TECHWRIGHT_WEB_TIMEOUT", "1800")),
                        help="Seconds a job may take before it is stopped (default: 1800)")  # fmt: skip
    parser.add_argument("--default-role", choices=("none", "reader", "author"),
                        default=env("TECHWRIGHT_WEB_DEFAULT_ROLE", "author"),
                        help="The role of a signed-in user in a shared space that gives them none (default: author)")  # fmt: skip
    parser.add_argument("--url", default=env("TECHWRIGHT_WEB_URL"),
                        help="The address people open the page at, such as http://techwright.lan, for links in "
                             "notifications and GitHub's sign-in (default: the address of each request)")  # fmt: skip
    parser.add_argument("--ntfy-url", default=env("TECHWRIGHT_WEB_NTFY_URL", "https://ntfy.sh"),
                        help="The ntfy server notifications are sent to (default: https://ntfy.sh)")  # fmt: skip
    parser.add_argument("--backup-dir", default=env("TECHWRIGHT_WEB_BACKUP_DIR"),
                        help="Where the nightly backups go, best on another disk "
                             "(default: .techwright/backups in the workspace)")  # fmt: skip
    parser.add_argument("--backup-hour", type=int, default=int(env("TECHWRIGHT_WEB_BACKUP_HOUR", "2")),
                        help="The hour of the night backups are made, local time (default: 2)")  # fmt: skip
    parser.add_argument("--background", action="store_true",
                        help="Run in the background, with no terminal to keep open: stop it with `techwright web stop` "
                             "or Quit in the page's account menu. Its log is .techwright/web/server.log")  # fmt: skip
    noise = parser.add_mutually_exclusive_group()
    noise.add_argument("-q", "--quiet", action="store_true", help="Only show warnings and errors")
    noise.add_argument("-v", "--verbose", action="store_true", help="Show debug detail")
    args = parser.parse_args(argv)
    if args.background:
        from techwright._logging import configure_logging

        configure_logging(quiet=args.quiet, verbose=args.verbose)
        return start_background(Path(args.root).resolve(), [a for a in (argv or []) if a != "--background"],
                                args.host, args.port)  # fmt: skip

    from techwright._logging import configure_logging

    configure_logging(quiet=args.quiet, verbose=args.verbose)
    try:
        import uvicorn

        from .app import Settings, create_app
    except ImportError as exc:
        if not install_web_packages(exc):
            return 2
        importlib.invalidate_caches()
        import uvicorn

        from .app import Settings, create_app

    from ..hub.store import Store
    from .people import hub_file

    root = Path(args.root).resolve()
    if not _first_admin(Store(hub_file(root)), env("TECHWRIGHT_WEB_PASSWORD"), args.host):
        return 2
    client_id, secret = env("TECHWRIGHT_WEB_GITHUB_CLIENT_ID"), env("TECHWRIGHT_WEB_GITHUB_CLIENT_SECRET")
    if bool(client_id) != bool(secret):
        logger.error(
            "GitHub sign-in needs both TECHWRIGHT_WEB_GITHUB_CLIENT_ID and TECHWRIGHT_WEB_GITHUB_CLIENT_SECRET"
        )
        return 2
    settings = Settings(
        root=root, workers=args.workers, timeout=args.timeout, default_role=args.default_role,
        github=_github_app(client_id, secret) if client_id else None, ntfy_url=args.ntfy_url, url=args.url,
        backup_dir=Path(args.backup_dir).resolve() if args.backup_dir else None, backup_hour=args.backup_hour,
        **_webhook(env("TECHWRIGHT_WEB_GITHUB_WEBHOOK_SECRET")),
    )  # fmt: skip
    app = create_app(settings)
    config = uvicorn.Config(app, host=args.host, port=args.port, log_level="warning" if args.quiet else "info",
                            timeout_graceful_shutdown=GRACE)  # fmt: skip
    server = uvicorn.Server(config)
    token = secrets.token_urlsafe(24)
    app.state.quit = lambda: setattr(server, "should_exit", True)
    app.state.stop_token = token
    record = server_record(root)
    logger.info("Workspace %s, on http://%s:%d/", root, args.host, args.port)
    logger.info('Stop it with Ctrl+C, Quit in the page\'s account menu, or `techwright web stop --root "%s"`', root)
    try:
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(json.dumps({"pid": os.getpid(), "host": args.host, "port": args.port, "token": token}),
                          encoding="utf-8")  # fmt: skip
        server.run()
    finally:
        try:
            if json.loads(record.read_text(encoding="utf-8")).get("pid") == os.getpid():
                record.unlink()
        except (OSError, ValueError):
            pass
    return 0


GRACE = 5  # seconds a stopping server waits for open connections, such as a page's live document
RECORD = Path(".techwright") / "web" / "server.json"  # the running server of a workspace: its process, port and token
LOG = Path(".techwright") / "web" / "server.log"  # what a server in the background prints


def server_record(root: Path) -> Path:
    return root / RECORD


def _local(host: str) -> str:
    return "127.0.0.1" if host in ("0.0.0.0", "::", "") else host


def start_background(root: Path, argv: list[str], host: str, port: int) -> int:
    """Start ``techwright web`` with ``argv`` as a process of its own, with no console, and wait until it answers."""
    import time
    import urllib.request

    log = root / LOG
    log.parent.mkdir(parents=True, exist_ok=True)
    command = [sys.executable, "-m", "techwright", "web", *argv]
    options: dict = {"start_new_session": True}
    if os.name == "nt":  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP | CREATE_NO_WINDOW
        options = {"creationflags": 0x00000008 | 0x00000200 | 0x08000000}
    with open(log, "ab") as out:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                   cwd=os.getcwd(), **options)  # fmt: skip
    address = f"http://{_local(host)}:{port}/"
    for _ in range(120):
        if process.poll() is not None:
            tail = log.read_text(encoding="utf-8", errors="replace").splitlines()[-8:]
            logger.error("techwright web stopped as it started:\n" + "\n".join(tail))
            return 2
        try:
            urllib.request.urlopen(address + "healthz", timeout=1).close()
            break
        except OSError:
            time.sleep(0.5)
    else:
        logger.error(f"techwright web did not answer at {address} within a minute. Its log: {log}")
        return 2
    logger.info(f"techwright web is running in the background on {address}")
    logger.info(f'Stop it with: techwright web stop --root "{root}"   Its log: {log}')
    return 0


def run_stop(argv: Sequence[str]) -> int:
    """``techwright web stop``: stop the server of a workspace, wherever it was started."""
    import time
    import urllib.error
    import urllib.request

    parser = argparse.ArgumentParser(prog="techwright web stop", description="Stop the techwright web of a workspace")
    parser.add_argument(
        "--root", default=os.environ.get("TECHWRIGHT_WEB_ROOT", "workspace"), help="The workspace folder"
    )
    args = parser.parse_args(argv)
    from techwright._logging import configure_logging

    configure_logging()
    root = Path(args.root).resolve()
    record = server_record(root)
    try:
        running = json.loads(record.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        logger.error(f"No techwright web is running for {root}")
        return 1
    address = f"http://{_local(running['host'])}:{running['port']}/api/server"
    request = urllib.request.Request(address, method="DELETE", headers={"X-Techwright-Stop": running["token"]})
    try:
        urllib.request.urlopen(request, timeout=5).close()
    except (urllib.error.URLError, OSError) as exc:
        if not _alive(running["pid"]):
            record.unlink(missing_ok=True)
            logger.info(f"techwright web for {root} had already stopped")
            return 0
        logger.warning(f"It did not answer ({exc}), so its process is stopped")
        _end(running["pid"])
    for _ in range(int(GRACE * 4) + 40):
        if not _alive(running["pid"]):
            record.unlink(missing_ok=True)
            logger.info(f"Stopped techwright web for {root}")
            return 0
        time.sleep(0.25)
    _end(running["pid"])
    record.unlink(missing_ok=True)
    logger.info(f"Stopped techwright web for {root}, which was still finishing")
    return 0


def _alive(pid: int) -> bool:
    if os.name == "nt":
        found = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH", "/FO", "CSV"], capture_output=True,
                               text=True, errors="replace")  # fmt: skip
        return f'"{pid}"' in found.stdout
    try:
        os.kill(pid, 0)
    except OSError:
        return False
    return True


def _end(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True)
    else:
        import signal

        try:
            os.kill(pid, signal.SIGTERM)
        except OSError:
            pass


def _first_admin(store, password: str | None, host: str) -> bool:
    """With no accounts: make the first admin from TECHWRIGHT_WEB_PASSWORD, or stay single-user on this computer.
    False when the server must not start."""
    if store.has_users():
        if password:
            logger.warning("TECHWRIGHT_WEB_PASSWORD is only for making the first admin, so it is not used now. "
                           "Remove it, and change passwords on the page")  # fmt: skip
        return True
    if password:
        store.add_user("admin", "Administrator", "admin@localhost", password=password, admin=True)
        logger.warning("Made the account admin, with the password in TECHWRIGHT_WEB_PASSWORD. Sign in as admin, "
                       "change its password, and add an account for each person")  # fmt: skip
        return True
    if host not in LOCAL:
        logger.error("Single-user mode is for this computer only, and there are no accounts yet. Add one first: "
                     "techwright web user add NAME --admin (or set TECHWRIGHT_WEB_PASSWORD for an admin named admin)")  # fmt: skip
        return False
    logger.info("Single-user mode: no accounts, so you are the one user. Add one with: techwright web user add")
    return True


def run_user(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="techwright web user", description="Manage the accounts of techwright web",
                                     epilog=USER_EXAMPLES, formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    parser.add_argument(
        "--root", default=os.environ.get("TECHWRIGHT_WEB_ROOT", "workspace"), help="The workspace folder"
    )
    commands = parser.add_subparsers(dest="command", required=True)
    add = commands.add_parser("add", help="Add an account; asks for its password")
    add.add_argument("login", help="The name to sign in with; for --github, the GitHub user name")
    add.add_argument("--name", default="", help="The full name, which authors commits (default: the login)")
    add.add_argument("--email", default="", help="The email, which authors commits")
    add.add_argument("--admin", action="store_true", help="An admin of the server and every space")
    add.add_argument("--github", action="store_true", help="Signs in with GitHub, so has no password here")
    commands.add_parser("list", help="List the accounts")
    password = commands.add_parser("password", help="Set an account's password")
    password.add_argument("login")
    remove = commands.add_parser("remove", help="Remove an account")
    remove.add_argument("login")
    args = parser.parse_args(argv)

    from techwright._logging import configure_logging

    from ..hub.store import Store, StoreError
    from .people import LOGIN, hub_file

    configure_logging()
    store = Store(hub_file(Path(args.root).resolve()))
    if args.command == "list":
        for user in store.users():
            kind = "GitHub" if user.github_id or not store.has_password(user.id) else "local"
            print(f"{user.login:20} {kind:7} {'admin' if user.admin else '':6} {user.name} <{user.email}>")
        return 0
    if args.command == "add":
        import re

        if not re.match(LOGIN, args.login):
            logger.error("A user name is letters, digits, dots, dashes and underscores, up to 39 of them")
            return 2
        secret = None if args.github else _ask_password()
        if secret == "":
            return 2
        try:
            user = store.add_user(args.login, args.name or args.login, args.email or f"{args.login}@localhost",
                                  password=secret, admin=args.admin)  # fmt: skip
        except StoreError as exc:
            logger.error("%s", exc)
            return 1
        print(f"added     {user.login}{' (admin)' if user.admin else ''}")
        return 0
    user = store.user_by_login(args.login)
    if user is None:
        logger.error("No user %s", args.login)
        return 1
    if args.command == "password":
        secret = _ask_password()
        if not secret:
            return 2
        store.set_password(user.id, secret)
        print(f"changed   the password of {user.login}")
        return 0
    store.delete_user(user.id)
    print(f"removed   {user.login}")
    return 0


def run_backup(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="techwright web backup",
                                     description="Back up the workspace's local-only projects and the server's users now")  # fmt: skip
    parser.add_argument(
        "--root", default=os.environ.get("TECHWRIGHT_WEB_ROOT", "workspace"), help="The workspace folder"
    )
    parser.add_argument("--to", default=os.environ.get("TECHWRIGHT_WEB_BACKUP_DIR"),
                        help="The backup folder (default: .techwright/backups in the workspace)")  # fmt: skip
    args = parser.parse_args(argv)

    from techwright._logging import configure_logging

    from ..hub.backup import backup
    from .people import hub_file

    configure_logging()
    root = Path(args.root).resolve()
    target = Path(args.to).resolve() if args.to else root / ".techwright" / "backups"
    for path in backup(root, hub_file(root), target):
        print(f"written   {path}")
    return 0


def _ask_password() -> str:
    """A password typed twice, of at least 8 characters, or "" after saying why not."""
    first = getpass.getpass("Password: ")
    if len(first) < 8:
        logger.error("A password has at least 8 characters")
        return ""
    if getpass.getpass("Again: ") != first:
        logger.error("The two passwords differ")
        return ""
    return first


def _github_app(client_id: str, secret: str):
    """The server's GitHub App: sign-in with its client id and secret, and, with its id and private key
    (TECHWRIGHT_WEB_GITHUB_APP_ID and TECHWRIGHT_WEB_GITHUB_PRIVATE_KEY, a .pem file), acting as the App itself,
    as a ruleset's bypass actor in a source repository whose branch needs reviews."""
    from ..hub.github import GitHubApp

    app_id = os.environ.get("TECHWRIGHT_WEB_GITHUB_APP_ID")
    key_file = os.environ.get("TECHWRIGHT_WEB_GITHUB_PRIVATE_KEY")
    key = ""
    if key_file:
        try:
            key = Path(key_file).read_text(encoding="utf-8")
        except OSError as exc:
            logger.warning("The GitHub App's private key %s cannot be read: %s", key_file, exc)
    return GitHubApp(client_id, secret, app_id=app_id or "", private_key=key)


def _webhook(secret: str | None) -> dict:
    """With a webhook secret, GitHub's pushes come through a relay at once, so remotes are polled every ten minutes
    rather than every minute, as a fallback."""
    return {"webhook_secret": secret, "poll": 600.0} if secret else {}
