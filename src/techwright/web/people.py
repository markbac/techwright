"""Who is using the page: signing in, accounts, roles in spaces, and notifications.

With no accounts, the server is in single-user mode: everyone who reaches it is the one user, named by
``git config``, and may do everything. Keep such a server on 127.0.0.1. Once there is an account, every
request needs one: a local account (name and password) or GitHub, through the server's GitHub App.
"""

from __future__ import annotations

import getpass
import logging
import secrets
import subprocess
import threading
import time
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from urllib.parse import urlencode

from fastapi import FastAPI, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from pydantic import BaseModel

from ..hub.github import GitHubApp, GitHubError, repository
from ..hub.notify import Notifier
from ..hub.roles import ROLES, rank
from ..hub.spaces import PERSONAL, Space, Spaces
from ..hub.store import Store, StoreError, User
from .workspace import Workspace, WorkspaceError

logger = logging.getLogger(__name__)

COOKIE = "techwright_session"
STATE_COOKIE = "techwright_github_state"
# Reachable before signing in. /c4/ is Structurizr Local, let through by its session's token (see arrange.py).
OPEN_PATHS = ("/healthz", "/login", "/auth/", "/static/", "/c4/", "/hooks/")  # /hooks/: checked by signature
PAGES = ("/", "/capture", "/library", "/diagrams")
LOGIN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,38}$"


def hub_file(root: Path) -> Path:
    """Where a workspace's server keeps its users: ``.techwright/hub.sqlite`` in the workspace."""
    return Path(root) / ".techwright" / "hub.sqlite"


def git_identity(folder: Path) -> tuple[str, str]:
    """The name and email of ``git config``, else the account's name."""

    def read(key: str) -> str:
        try:
            done = subprocess.run(["git", "config", key], cwd=folder, capture_output=True, text=True, timeout=10)
            return done.stdout.strip()
        except (OSError, subprocess.SubprocessError):
            return ""

    account = _account_name()
    return read("user.name") or account, read("user.email") or f"{account}@localhost"


def _account_name() -> str:
    """The account's name, or ``techwright`` when it has none: a container run as a uid with no
    entry in ``/etc/passwd``, and no ``USER`` or ``LOGNAME``, as the Docker server runs."""
    try:
        return getpass.getuser()
    except (KeyError, OSError):
        return "techwright"


@dataclass
class People:
    """The server's people: its store, its spaces, its notifications, and how to sign in."""

    workspace: Workspace
    store: Store
    spaces: Spaces
    notifier: Notifier
    github: GitHubApp | None = None
    solo: User = field(default_factory=lambda: User(0, "local", "local", "local@localhost", admin=True))

    @property
    def single_user(self) -> bool:
        return not self.store.has_users()

    def user(self, request: Request) -> User | None:
        if self.single_user:
            return self.solo
        return self.store.session_user(request.cookies.get(COOKIE))

    def role(self, user: User, path: str) -> tuple[Space, str | None]:
        space = self.spaces.at(path)
        return space, self.spaces.role(user, space)

    def need(self, request: Request, path: str, role: str = "reader") -> Space | None:
        """The space of ``path``, when the user has at least ``role`` in it; else the request is refused.
        None for a top-level name that is not a project yet: anyone signed in may make a project."""
        text = (path or "").replace("\\", "/").strip("/")
        self.workspace.resolve(text)  # a path outside the workspace is refused as such
        if not text:
            raise WorkspaceError("Choose a project first")
        first = text.split("/", 1)[0]
        if not self.workspace.resolve(first).is_dir():  # resolve: a change, project~change, is its worktree
            if "/" in text:
                raise WorkspaceError(f"Not found: {first}", 404)
            return None  # a new project, or a loose file, which the workspace refuses itself
        space, have = self.role(request.state.user, text)
        if rank(have) < rank(role):
            what = "see" if role == "reader" else "change"
            raise WorkspaceError(f"You cannot {what} {space.id}: that needs the {role} role", 403)
        return space

    def readable(self, user: User, path: str) -> bool:
        return rank(self.role(user, path)[1]) >= rank("reader")

    def notify(self, user_id: int, kind: str, text: str, link: str = "", *, once: bool = False) -> None:
        if not self.single_user and user_id:
            self.notifier.notify(user_id, kind, text, link, once=once)

    def check_github_access(self, user: User, token: str) -> None:
        """Warn the user and the admins about each space the user may change but whose repository they cannot
        push to through the App."""
        assert self.github is not None
        checked: dict[tuple[str, str], bool] = {}
        for entry in sorted(self.workspace.root.iterdir()):
            if not entry.is_dir() or entry.name.startswith((".", PERSONAL)):
                continue
            for space in self.spaces.of_project(entry.name):
                if rank(self.spaces.role(user, space)) < rank("author"):
                    continue
                repo = repository(self.workspace.root / space.folder)
                if repo is None:
                    continue
                if repo not in checked:
                    try:
                        checked[repo] = self.github.can_push(token, *repo)
                    except GitHubError as exc:
                        logger.warning("Could not check %s's access to %s/%s: %s", user.login, *repo, exc)
                        checked[repo] = True
                if checked[repo]:
                    continue
                text = (f"{user.login} may change {space.id}, but cannot push to {repo[0]}/{repo[1]} on GitHub: "
                        "give them write access there, or install the server's GitHub App on it")  # fmt: skip
                for admin in [user, *(u for u in self.store.users() if u.admin and u.id != user.id)]:
                    self.notify(admin.id, "access", text, once=True)


class LoginBody(BaseModel):
    login: str
    password: str


class NewUserBody(BaseModel):
    login: str
    name: str = ""
    email: str = ""
    password: str | None = None  # none: the user signs in with GitHub, with this login
    admin: bool = False


class UserBody(BaseModel):
    name: str | None = None
    email: str | None = None
    admin: bool | None = None
    password: str | None = None


class MeBody(BaseModel):
    name: str | None = None
    email: str | None = None
    ntfy_topic: str | None = None


class PasswordBody(BaseModel):
    current: str
    new: str


class GrantBody(BaseModel):
    login: str
    role: str | None  # none takes the granted role away


class ReadBody(BaseModel):
    ids: list[int] | None = None  # none: every one


def install(app: FastAPI, people: People) -> None:
    """The sign-in check on every request, and the routes for accounts, roles and notifications."""
    static = resources.files("techwright.web") / "static"
    store = people.store

    @app.middleware("http")
    async def signed_in(request: Request, call_next):
        path = request.url.path
        if not path.startswith(OPEN_PATHS):
            user = people.user(request)
            if user is None:
                if path in PAGES:  # A page sends the browser to sign in; the API answers 401
                    after = ""
                    if path == "/diagrams" and request.url.query:  # a link to one diagram: back to it once signed in
                        after = "?" + urlencode({"next": f"{path}?{request.url.query}"})
                    return RedirectResponse("/login" + after, 303)
                return JSONResponse({"error": "Sign in first"}, 401)
            request.state.user = user
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        return response

    def me(request: Request) -> User:
        return request.state.user

    def admin(request: Request) -> User:
        user = me(request)
        if not user.admin:
            raise WorkspaceError("Only an admin can do that", 403)
        return user

    def set_session(response: Response, request: Request, user: User) -> None:
        # Lax, not strict: the way back from GitHub's sign-in, and a notification's link, come from another site.
        # Every change is a POST, PUT, PATCH or DELETE, which lax keeps other sites from sending.
        response.set_cookie(COOKIE, store.new_session(user.id), max_age=30 * 86400, httponly=True, samesite="lax",
                            secure=request.url.scheme == "https")  # fmt: skip

    # --- signing in ----------------------------------------------------------------------------

    @app.get("/login", response_class=HTMLResponse)
    def login_page(request: Request):
        if people.single_user or people.user(request):
            return RedirectResponse("/", 303)
        return HTMLResponse(
            static.joinpath("login.html").read_text(encoding="utf-8"), headers={"Cache-Control": "no-store"}
        )

    @app.get("/auth/methods")
    def methods():
        return {"password": True, "github": people.github is not None}

    @app.post("/auth/login")
    def login(body: LoginBody, request: Request):
        user = store.check_password(body.login.strip(), body.password)
        if user is None:
            time.sleep(1)  # a guess a second, at most
            return JSONResponse({"error": "That name and password do not match"}, 401)
        response = JSONResponse({"user": user.public()})
        set_session(response, request, user)
        return response

    @app.post("/auth/logout")
    def logout(request: Request):
        token = request.cookies.get(COOKIE)
        if token:
            store.end_session(token)
        response = JSONResponse({"ok": True})
        response.delete_cookie(COOKIE)
        return response

    def callback_url(request: Request) -> str:
        base = people.notifier.page_url or str(request.base_url).rstrip("/")
        return base + "/auth/github/callback"

    @app.get("/auth/github")
    def github_start(request: Request):
        if people.github is None:
            return RedirectResponse("/login", 303)
        state = secrets.token_urlsafe(16)
        response = RedirectResponse(people.github.authorize_url(state, callback_url(request)), 303)
        response.set_cookie(STATE_COOKIE, state, max_age=600, httponly=True, samesite="lax",
                            secure=request.url.scheme == "https")  # fmt: skip
        return response

    @app.get("/auth/github/callback")
    def github_back(request: Request, code: str = Query(""), state: str = Query("")):
        expected = request.cookies.get(STATE_COOKIE)
        if people.github is None or not code or not expected or not secrets.compare_digest(state, expected):
            return _refused("The GitHub sign-in did not come from this page. Try again.")
        try:
            token = people.github.user_token(code, callback_url(request))
            profile = people.github.profile(token["access"])
        except GitHubError as exc:
            return _refused(str(exc))
        user = store.user_by_github(profile["id"])
        if user is None:  # the first sign-in: the account an admin added for this GitHub login
            waiting = store.user_by_login(profile["login"])
            if waiting is None or waiting.github_id is not None:
                return _refused(f"There is no account for {profile['login']} here. Ask an admin to add one.")
            if store.has_password(waiting.id):
                return _refused(f"{profile['login']} is a local account here: sign in with its password.")
            store.link_github(waiting.id, profile["id"])
            user = store.update_user(waiting.id, name=profile["name"], email=profile["email"])
        store.save_token(user.id, token["access"], token["refresh"], token["expires"])  # to push as them
        threading.Thread(target=people.check_github_access, args=(user, token["access"]), daemon=True).start()
        response = RedirectResponse("/", 303)
        set_session(response, request, user)
        response.delete_cookie(STATE_COOKIE)
        return response

    # --- the signed-in user --------------------------------------------------------------------

    @app.get("/api/me")
    def whoami(request: Request):
        user = me(request)
        return {**user.public(), "single_user": people.single_user,
                "unread": 0 if people.single_user else store.unread(user.id)}  # fmt: skip

    @app.put("/api/me")
    def change_me(body: MeBody, request: Request):
        user = me(request)
        if people.single_user:
            raise WorkspaceError("In single-user mode, your name and email are those of git config")
        fields = {k: v.strip() for k, v in body.model_dump().items() if v is not None}
        if user.github_id is not None and ({"name", "email"} & fields.keys()):
            raise WorkspaceError("Your name and email come from GitHub")
        return store.update_user(user.id, **fields).public()

    @app.post("/api/me/password")
    def change_password(body: PasswordBody, request: Request):
        user = me(request)
        if store.check_password(user.login, body.current) is None:
            raise WorkspaceError("Your current password is not that", 403)
        _check_password(body.new)
        store.set_password(user.id, body.new)
        return {"ok": True}

    @app.get("/api/notifications")
    def notifications(request: Request):
        user = me(request)
        return [] if people.single_user else store.notifications(user.id)

    @app.post("/api/notifications/read")
    def read(body: ReadBody, request: Request):
        store.mark_read(me(request).id, body.ids)
        return {"unread": store.unread(me(request).id)}

    # --- accounts (admins) ---------------------------------------------------------------------

    @app.get("/api/users")
    def users(request: Request):
        me(request)  # everyone may see who is here, to share a space with them
        return [{**u.public(), "awaiting_github": u.github_id is None and not store.has_password(u.id)}
                for u in store.users()]  # fmt: skip

    @app.post("/api/users")
    def add_user(body: NewUserBody, request: Request):
        if not people.single_user:
            admin(request)
        login = body.login.strip()
        _check_login(login)
        if body.password is not None:
            _check_password(body.password)
        first = people.single_user
        if first and body.password is None:
            raise WorkspaceError("The first account needs a password, to sign in with")
        try:
            user = store.add_user(login, body.name.strip() or login, body.email.strip() or f"{login}@localhost",
                                  password=body.password, admin=body.admin or first)  # fmt: skip
        except StoreError as exc:
            raise WorkspaceError(str(exc), 409) from None
        response = JSONResponse(user.public())
        if first and body.password:  # the first account ends single-user mode: its maker is signed in as it
            set_session(response, request, user)
        return response

    @app.patch("/api/users/{login}")
    def change_user(login: str, body: UserBody, request: Request):
        admin(request)
        user = _known(store, login)
        if body.password is not None:
            _check_password(body.password)
            store.set_password(user.id, body.password)
        if body.admin is False and user.admin and sum(u.admin for u in store.users()) == 1:
            raise WorkspaceError("Keep at least one admin")
        fields = {
            k: v for k, v in {"name": body.name, "email": body.email, "admin": body.admin}.items() if v is not None
        }
        return store.update_user(user.id, **fields).public()

    @app.delete("/api/users/{login}")
    def remove_user(login: str, request: Request):
        if admin(request).login == login:
            raise WorkspaceError("You cannot remove your own account")
        store.delete_user(_known(store, login).id)
        return {"removed": login}

    # --- roles in spaces -----------------------------------------------------------------------

    @app.get("/api/spaces")
    def spaces(request: Request, project: str = Query(...)):
        user = me(request)
        people.workspace.resolve(project, must_exist=True)
        shown = []
        for space in people.spaces.of_project(project):
            role = people.spaces.role(user, space)
            if role is None:
                continue
            entry = {"id": space.id, "folder": space.folder, "role": role, "personal": space.owner is not None}
            if role == "admin" and not people.single_user:
                by_id = {u.id: u.login for u in store.users()}
                entry["granted"] = {by_id[uid]: r for uid, r in store.grants(space.id).items() if uid in by_id}
                entry["from_file"] = space.roles
            shown.append(entry)
        return {"roles": ROLES, "default_role": people.spaces.default_role or "none", "spaces": shown}

    @app.put("/api/spaces/{space_id}/roles")
    def grant(space_id: str, body: GrantBody, request: Request):
        user = me(request)
        space = people.spaces.by_id(space_id)
        if space is None:
            raise WorkspaceError(f"No space {space_id}", 404)
        if people.spaces.role(user, space) != "admin":
            raise WorkspaceError(f"Only an admin of {space_id} can give roles in it", 403)
        target = _known(store, body.login)
        if body.role is not None and body.role not in ROLES:
            raise WorkspaceError(f"A role is one of {', '.join(ROLES)}")
        store.grant(space.id, target.id, body.role)
        if target.id != user.id:
            text = (f"{user.name} gave you the {body.role} role in {space.id}" if body.role
                    else f"{user.name} took away your role in {space.id}")  # fmt: skip
            people.notify(target.id, "role", text, "/#" + space.folder)
        return {"space": space.id, "login": target.login, "role": body.role}


def _known(store: Store, login: str) -> User:
    user = store.user_by_login(login)
    if user is None:
        raise WorkspaceError(f"No user {login}", 404)
    return user


def _check_login(login: str) -> None:
    import re

    if not re.match(LOGIN, login):
        raise WorkspaceError("A user name is letters, digits, dots, dashes and underscores, up to 39 of them")


def _check_password(password: str) -> None:
    if len(password) < 8:
        raise WorkspaceError("A password has at least 8 characters")


def _refused(message: str) -> HTMLResponse:
    from html import escape

    page = (f"<!doctype html><meta charset='utf-8'><title>Not signed in</title><body style='font:15px sans-serif;"
            f"padding:2em'><p>{escape(message)}</p><p><a href='/login'>Back to sign in</a></p>")  # fmt: skip
    return HTMLResponse(page, 403)
