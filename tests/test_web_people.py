"""techwright web's people: single-user mode, accounts, roles in spaces, GitHub sign-in and notifications."""

from __future__ import annotations

import subprocess
import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("multipart")

from fastapi.testclient import TestClient  # noqa: E402

from techwright.hub.github import GitHubApp  # noqa: E402
from techwright.hub.store import Store, hash_password, password_matches  # noqa: E402
from techwright.web import cli as web_cli  # noqa: E402
from techwright.web.app import Settings, create_app  # noqa: E402
from techwright.web.jobs import JobManager  # noqa: E402
from techwright.web.people import git_identity, hub_file  # noqa: E402

PASSWORD = "correct horse"


@pytest.fixture
def root(tmp_path):
    workspace = tmp_path / "ws"
    (workspace / "demo" / "design").mkdir(parents=True)
    (workspace / "demo" / "guide.md").write_text("# Guide\n", encoding="utf-8")
    (workspace / "demo" / "design" / "arch.md").write_text("# Architecture\n", encoding="utf-8")
    (workspace / "other").mkdir()
    (workspace / "other" / "notes.md").write_text("# Notes\n", encoding="utf-8")
    return workspace


@pytest.fixture
def sent():
    return []


def server(root, sent, **settings):
    app = create_app(Settings(root=root, notify_send=lambda url, message: sent.append((url, message)), **settings),
                     JobManager(1, timeout=60))  # fmt: skip
    return TestClient(app)


def add(root, login, *, admin=False, password=PASSWORD):
    return Store(hub_file(root)).add_user(login, login.title(), f"{login}@example.com", password=password, admin=admin)


def signed_in(client, login, password=PASSWORD):
    assert client.post("/auth/login", json={"login": login, "password": password}).is_success
    return client


# --- passwords and the store ----------------------------------------------------------------------


def test_passwords_are_hashed_and_checked():
    stored = hash_password("s3cret-pass")
    assert stored.startswith("scrypt$") and "s3cret" not in stored
    assert password_matches("s3cret-pass", stored) and not password_matches("other", stored)
    assert stored != hash_password("s3cret-pass")  # salted


def test_sessions_are_kept_by_their_hash(tmp_path):
    store = Store(tmp_path / "hub.sqlite")
    user = store.add_user("alice", "Alice", "a@example.com", password=PASSWORD)
    token = store.new_session(user.id)
    assert store.session_user(token).login == "alice"
    assert token not in (tmp_path / "hub.sqlite").read_bytes().decode("latin-1")
    store.end_session(token)
    assert store.session_user(token) is None


# --- single-user mode and signing in --------------------------------------------------------------------


def test_with_no_accounts_everyone_is_the_one_user(root, sent):
    with server(root, sent) as client:
        me = client.get("/api/me").json()
        assert me["single_user"] and me["admin"]
        assert {p["name"] for p in client.get("/api/projects").json()} == {"demo", "other"}
        assert client.put("/api/file", json={"path": "demo/guide.md", "text": "# Changed\n"}).is_success


def test_the_first_account_ends_single_user_mode_and_is_signed_in(root, sent):
    with server(root, sent) as client:
        made = client.post("/api/users", json={"login": "alice", "password": PASSWORD})
        assert made.is_success and made.json()["admin"]
        assert client.get("/api/me").json()["login"] == "alice"
        assert client.post("/api/users", json={"login": "bob"}).is_success  # alice is an admin, so may add more
    with server(root, sent) as stranger:
        assert stranger.get("/api/projects").status_code == 401


def test_the_first_account_needs_a_password(root, sent):
    with server(root, sent) as client:
        assert client.post("/api/users", json={"login": "alice"}).status_code == 400


def test_with_accounts_every_request_signs_in(root, sent):
    add(root, "alice")
    with server(root, sent) as client:
        assert client.get("/api/projects").status_code == 401
        page = client.get("/", follow_redirects=False)
        assert page.status_code == 303 and page.headers["location"] == "/login"
        assert client.get("/login").is_success and client.get("/healthz").is_success
        wrong = client.post("/auth/login", json={"login": "alice", "password": "nope"})
        assert wrong.status_code == 401
        right = client.post("/auth/login", json={"login": "alice", "password": PASSWORD})
        assert right.is_success and "httponly" in right.headers["set-cookie"].lower()
        assert "samesite=lax" in right.headers["set-cookie"].lower()
        assert client.get("/api/me").json()["login"] == "alice"
        assert client.post("/auth/logout").is_success
        assert client.get("/api/projects").status_code == 401


def test_a_user_changes_their_password_and_ntfy_topic(root, sent):
    add(root, "alice")
    with server(root, sent) as client:
        signed_in(client, "alice")
        assert client.post("/api/me/password", json={"current": "wrong", "new": "another one"}).status_code == 403
        assert client.post("/api/me/password", json={"current": PASSWORD, "new": "short"}).status_code == 400
        assert client.post("/api/me/password", json={"current": PASSWORD, "new": "another one"}).is_success
        assert client.put("/api/me", json={"ntfy_topic": "alice-docs"}).json()["ntfy_topic"] == "alice-docs"
    assert Store(hub_file(root)).check_password("alice", "another one")


def test_only_admins_manage_accounts(root, sent):
    add(root, "alice", admin=True)
    add(root, "bob")
    with server(root, sent) as client:
        signed_in(client, "bob")
        assert client.post("/api/users", json={"login": "carol", "password": PASSWORD}).status_code == 403
        assert client.delete("/api/users/alice").status_code == 403
        assert [u["login"] for u in client.get("/api/users").json()] == ["alice", "bob"]
    with server(root, sent) as client:
        signed_in(client, "alice")
        assert client.patch("/api/users/alice", json={"admin": False}).status_code == 400  # the last admin
        assert client.delete("/api/users/alice").status_code == 400
        assert client.patch("/api/users/bob", json={"password": "a new password"}).is_success
        assert client.delete("/api/users/bob").is_success


# --- roles in spaces --------------------------------------------------------------------------------------


def test_the_default_role_lets_a_user_edit_shared_spaces(root, sent):
    add(root, "alice", admin=True)
    add(root, "bob")
    with server(root, sent) as client:
        signed_in(client, "bob")
        assert client.put("/api/file", json={"path": "demo/guide.md", "text": "# Bob's\n"}).is_success


def test_a_reader_reads_but_does_not_change(root, sent):
    add(root, "bob")
    add(root, "alice", admin=True)
    with server(root, sent, default_role="reader") as client:
        signed_in(client, "bob")
        assert client.get("/api/file", params={"path": "demo/guide.md"}).is_success
        refused = client.put("/api/file", json={"path": "demo/guide.md", "text": "x"})
        assert refused.status_code == 403 and "author" in refused.json()["error"]
        assert client.post("/api/mkdir", json={"path": "demo/new"}).status_code == 403
        assert client.delete("/api/path", params={"path": "demo/guide.md"}).status_code == 403
        assert client.post("/api/build", json={"project": "demo"}).status_code == 403


def test_with_no_default_role_only_given_spaces_are_seen(root, sent):
    bob = add(root, "bob")
    add(root, "alice", admin=True)
    Store(hub_file(root)).grant("other", bob.id, "reader")
    with server(root, sent, default_role="none") as client:
        signed_in(client, "bob")
        assert [p["name"] for p in client.get("/api/projects").json()] == ["other"]
        assert client.get("/api/file", params={"path": "demo/guide.md"}).status_code == 403
        assert client.get("/raw/demo/guide.md").status_code == 403
        assert client.get("/api/tree", params={"path": "demo"}).status_code == 403


def test_roles_from_techwright_yml_name_folders_as_spaces(root, sent):
    (root / "demo" / "techwright.yml").write_text(
        "spaces:\n  design:\n    path: design\n    roles: {author: [bob]}\n", encoding="utf-8"
    )
    add(root, "alice", admin=True)
    add(root, "bob")
    with server(root, sent, default_role="none") as client:
        signed_in(client, "bob")
        assert [p["name"] for p in client.get("/api/projects").json()] == ["demo"]
        tree = client.get("/api/tree", params={"path": "demo"}).json()
        assert [c["path"] for c in tree["children"]] == ["demo/design"]  # only what bob may see
        assert client.put("/api/file", json={"path": "demo/design/arch.md", "text": "# Bob's\n"}).is_success
        assert client.put("/api/file", json={"path": "demo/guide.md", "text": "x"}).status_code == 403
        spaces = client.get("/api/spaces", params={"project": "demo"}).json()["spaces"]
        assert [(s["id"], s["role"]) for s in spaces] == [("demo:design", "author")]


def test_the_highest_role_wins_and_admins_of_a_space_grant_roles(root, sent):
    (root / "demo" / "techwright.yml").write_text(
        "spaces:\n  all:\n    path: .\n    roles: {reader: [bob], admin: [carol]}\n", encoding="utf-8"
    )
    add(root, "alice", admin=True)
    add(root, "bob")
    add(root, "carol")
    with server(root, sent, default_role="none") as client:
        signed_in(client, "bob")
        assert client.put("/api/file", json={"path": "demo/guide.md", "text": "x"}).status_code == 403
        assert client.put("/api/spaces/demo/roles", json={"login": "bob", "role": "author"}).status_code == 403
    with server(root, sent, default_role="none") as client:
        signed_in(client, "carol")
        assert client.put("/api/spaces/demo/roles", json={"login": "bob", "role": "author"}).is_success
        info = client.get("/api/spaces", params={"project": "demo"}).json()["spaces"][0]
        assert info["granted"] == {"bob": "author"} and info["from_file"] == {"reader": ["bob"], "admin": ["carol"]}
    with server(root, sent, default_role="none") as client:
        signed_in(client, "bob")
        assert client.put("/api/file", json={"path": "demo/guide.md", "text": "x"}).is_success  # author beats reader
        notes = client.get("/api/notifications").json()
        assert notes[0]["kind"] == "role" and "author role in demo" in notes[0]["text"]
        assert client.get("/api/me").json()["unread"] == 1
        assert client.post("/api/notifications/read", json={}).json() == {"unread": 0}


def test_a_personal_space_is_its_owners_alone(root, sent):
    add(root, "alice", admin=True)
    add(root, "bob")
    add(root, "carol")
    with server(root, sent) as client:
        signed_in(client, "bob")
        assert client.post("/api/projects", json={"name": "@bob"}).is_success
        assert client.post("/api/projects", json={"name": "@carol"}).status_code == 400
        assert client.put("/api/file", json={"path": "@bob/idea.md", "text": "# Idea\n"}).is_success
    with server(root, sent) as client:
        signed_in(client, "carol")
        assert "@bob" not in [p["name"] for p in client.get("/api/projects").json()]
        assert client.get("/api/file", params={"path": "@bob/idea.md"}).status_code == 403
    with server(root, sent) as client:
        signed_in(client, "bob")
        assert client.put("/api/spaces/@bob/roles", json={"login": "carol", "role": "reader"}).is_success
    with server(root, sent) as client:
        signed_in(client, "carol")
        assert client.get("/api/file", params={"path": "@bob/idea.md"}).is_success


def test_whoever_makes_a_project_is_its_admin(root, sent):
    add(root, "alice", admin=True)
    add(root, "bob")
    with server(root, sent, default_role="reader") as client:
        signed_in(client, "bob")
        assert client.post("/api/projects", json={"name": "pump"}).is_success
        assert client.put("/api/file", json={"path": "pump/a.md", "text": "# A\n"}).is_success
        assert client.delete("/api/path", params={"path": "demo"}).status_code == 403  # not bob's


def test_jobs_are_seen_by_who_may_see_their_project_and_tell_who_started_them(root, sent):
    add(root, "alice", admin=True)
    bob = add(root, "bob")
    Store(hub_file(root)).update_user(bob.id, ntfy_topic="bob-topic")
    with server(root, sent, default_role="none") as client:
        Store(hub_file(root)).grant("demo", bob.id, "author")
        signed_in(client, "bob")
        job = client.post("/api/check", json={"path": "demo"}).json()
        deadline = time.time() + 60
        while client.get(f"/api/jobs/{job['id']}").json()["finished"] is None and time.time() < deadline:
            time.sleep(0.1)
        while not sent and time.time() < deadline:
            time.sleep(0.05)
        assert client.get("/api/notifications").json()[0]["kind"] == "job"
        url, message = sent[0]
        assert url == "https://ntfy.sh" and message["topic"] == "bob-topic" and "Check demo" in message["message"]
    with server(root, sent, default_role="none") as client:
        add(root, "carol")
        signed_in(client, "carol")
        assert client.get("/api/jobs").json() == []


# --- GitHub ------------------------------------------------------------------------------------------------


class FakeGitHub:
    """GitHub's sign-in and API, as GitHubApp asks them."""

    def __init__(self, login="bob", push=False):
        self.login, self.push = login, push

    def __call__(self, method, url, headers, data=None):
        if url.endswith("/login/oauth/access_token"):
            return (200, {"access_token": "user-token"}) if data["code"] == "good" else (200, {"error": "bad_code"})
        if url.endswith("/user"):
            return 200, {"id": 42, "login": self.login, "name": "Bob Builder"}
        if "/repos/" in url:
            return 200, {"permissions": {"push": self.push}}
        return 404, {}


def github_client(root, sent, fake):
    app = GitHubApp("client-id", "client-secret", http=fake)
    return server(root, sent, github=app, url="http://techwright.lan")


def signed_in_with_github(client, code="good"):
    start = client.get("/auth/github", follow_redirects=False)
    assert start.status_code == 303 and start.headers["location"].startswith("https://github.com/login/oauth/authorize")
    assert "redirect_uri=http%3A%2F%2Ftechwright.lan%2Fauth%2Fgithub%2Fcallback" in start.headers["location"]
    state = start.headers["location"].split("state=")[1]
    return client.get("/auth/github/callback", params={"code": code, "state": state}, follow_redirects=False)


def test_github_sign_in_for_an_account_an_admin_added(root, sent):
    add(root, "alice", admin=True)
    add(root, "bob", password=None)
    with github_client(root, sent, FakeGitHub()) as client:
        assert client.get("/auth/methods").json() == {"password": True, "github": True}
        back = signed_in_with_github(client)
        assert back.status_code == 303 and back.headers["location"] == "/"
        me = client.get("/api/me").json()
        assert me["login"] == "bob" and me["name"] == "Bob Builder" and me["github"]
        assert me["email"] == "42+bob@users.noreply.github.com"


def test_github_sign_in_is_refused_without_an_account_or_with_a_forged_state(root, sent):
    add(root, "alice", admin=True)
    with github_client(root, sent, FakeGitHub(login="mallory")) as client:
        assert signed_in_with_github(client).status_code == 403
        assert client.get("/api/projects").status_code == 401
        client.get("/auth/github", follow_redirects=False)
        forged = client.get("/auth/github/callback", params={"code": "good", "state": "guessed"})
        assert forged.status_code == 403


def test_a_local_account_is_not_taken_over_by_a_github_user_of_its_name(root, sent):
    add(root, "alice", admin=True)
    add(root, "bob")  # a local bob, with a password
    with github_client(root, sent, FakeGitHub()) as client:
        refused = signed_in_with_github(client)
        assert refused.status_code == 403 and "local account" in refused.text


def test_a_github_user_who_cannot_push_to_a_spaces_repository_is_warned(root, sent):
    subprocess.run(["git", "init", "-q", str(root / "demo")], check=True)
    subprocess.run(["git", "-C", str(root / "demo"), "remote", "add", "origin", "https://github.com/acme/demo.git"],
                   check=True)  # fmt: skip
    add(root, "alice", admin=True)
    add(root, "bob", password=None)
    with github_client(root, sent, FakeGitHub(push=False)) as client:
        signed_in_with_github(client)
        deadline = time.time() + 30
        while not client.get("/api/notifications").json() and time.time() < deadline:
            time.sleep(0.05)
        note = client.get("/api/notifications").json()[0]
        assert note["kind"] == "access" and "acme/demo" in note["text"]
    with server(root, sent) as client:
        signed_in(client, "alice")
        assert "acme/demo" in client.get("/api/notifications").json()[0]["text"]  # and the admins are told


# --- the command line --------------------------------------------------------------------------------------


def test_the_server_stays_on_this_computer_while_it_has_no_accounts(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("TECHWRIGHT_WEB_PASSWORD", raising=False)
    monkeypatch.setattr("uvicorn.Server.run", lambda server: None)
    assert web_cli.run_web(["--root", str(tmp_path / "ws"), "--host", "0.0.0.0", "-q"]) == 2
    assert "Single-user mode is for this computer only" in capsys.readouterr().err
    assert web_cli.run_web(["--root", str(tmp_path / "ws"), "-q"]) == 0


def test_the_old_shared_password_becomes_the_first_admin(tmp_path, monkeypatch):
    monkeypatch.setenv("TECHWRIGHT_WEB_PASSWORD", "the old one")
    monkeypatch.setattr("uvicorn.Server.run", lambda server: None)
    assert web_cli.run_web(["--root", str(tmp_path / "ws"), "--host", "0.0.0.0", "-q"]) == 0
    admin = Store(hub_file(tmp_path / "ws")).check_password("admin", "the old one")
    assert admin is not None and admin.admin


def test_github_sign_in_needs_both_its_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("TECHWRIGHT_WEB_GITHUB_CLIENT_ID", "id-only")
    monkeypatch.delenv("TECHWRIGHT_WEB_GITHUB_CLIENT_SECRET", raising=False)
    monkeypatch.setattr("uvicorn.Server.run", lambda server: None)
    assert web_cli.run_web(["--root", str(tmp_path / "ws"), "-q"]) == 2


def test_accounts_are_managed_from_the_command_line(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("getpass.getpass", lambda prompt="": PASSWORD)
    ws = str(tmp_path / "ws")
    assert web_cli.run_web(["user", "--root", ws, "add", "alice", "--admin", "--email", "alice@example.com"]) == 0
    assert web_cli.run_web(["user", "--root", ws, "add", "bob", "--github"]) == 0
    assert web_cli.run_web(["user", "--root", ws, "add", "alice"]) == 1
    assert web_cli.run_web(["user", "--root", ws, "list"]) == 0
    listed = capsys.readouterr().out
    assert "alice" in listed and "admin" in listed and "GitHub" in listed
    assert web_cli.run_web(["user", "--root", ws, "remove", "bob"]) == 0
    assert [u.login for u in Store(hub_file(tmp_path / "ws")).users()] == ["alice"]


def test_the_server_has_a_git_name_when_its_account_has_none(tmp_path, monkeypatch):
    # The Docker server runs as a uid with no entry in /etc/passwd and, on a fresh install, no git config.
    def no_account():
        raise KeyError("getpwuid(): uid not found: 1000")

    monkeypatch.setattr("getpass.getuser", no_account)
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    monkeypatch.delenv("GIT_CONFIG_GLOBAL", raising=False)
    assert git_identity(tmp_path) == ("techwright", "techwright@localhost")


# --- stopping the server ----------------------------------------------------------------------------


def test_only_an_admin_or_the_servers_token_stops_the_server(root):
    add(root, "boss", admin=True)
    add(root, "bob")
    stopped = []
    with server(root, []) as client:
        client.app.state.quit = lambda: stopped.append(True)
        client.app.state.stop_token = "tok"
        assert client.delete("/api/server").status_code == 401, "not signed in"
        signed_in(client, "bob")
        assert client.delete("/api/server").status_code == 403 and not stopped
        assert client.delete("/api/server", headers={"X-Techwright-Stop": "wrong"}).status_code == 403
        assert client.delete("/api/server", headers={"X-Techwright-Stop": "tok"}).json() == {"stopping": True}
        assert stopped == [True], "techwright web stop's token"
        client.post("/auth/logout")
        signed_in(client, "boss")
        assert client.delete("/api/server").is_success and stopped == [True, True]


def test_a_server_not_run_by_techwright_web_says_it_cannot_stop_itself(root):
    with server(root, []) as client:  # single-user mode: you are the admin
        assert client.delete("/api/server").status_code == 409


def test_web_stop_says_when_nothing_is_running(tmp_path, capsys):
    from techwright.web.cli import run_stop

    assert run_stop(["--root", str(tmp_path)]) == 1
    assert "No techwright web is running" in capsys.readouterr().err
