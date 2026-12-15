"""Live editing: browsers share one document per file over a WebSocket, in Yjs's sync protocol.

pycrdt plays the browsers, as it speaks the same protocol as Yjs.
"""

from __future__ import annotations

import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("pycrdt.websocket")

from fastapi.testclient import TestClient  # noqa: E402
from pycrdt import (  # noqa: E402
    Doc,
    Text,
    YMessageType,
    create_sync_message,
    create_update_message,
    handle_sync_message,
)
from starlette.websockets import WebSocketDisconnect  # noqa: E402

from techwright.hub.git import git  # noqa: E402
from techwright.hub.store import Store  # noqa: E402
from techwright.web.app import Settings, create_app  # noqa: E402
from techwright.web.jobs import JobManager  # noqa: E402
from techwright.web.people import hub_file  # noqa: E402

PASSWORD = "correct horse"


class Browser:
    """One browser's copy of a file's live document."""

    def __init__(self, socket):
        self.socket, self.doc = socket, Doc()
        self.text = self.doc.get("text", type=Text)
        self.socket.send_bytes(create_sync_message(self.doc))

    def receive(self, until, most=20):
        """Take messages from the server until ``until()`` holds."""
        for _ in range(most):
            if until():
                return
            message = self.socket.receive_bytes()
            if message[0] == YMessageType.SYNC:
                reply = handle_sync_message(message[1:], self.doc)
                if reply is not None:
                    self.socket.send_bytes(reply)
        assert until(), str(self.text)

    def type(self, at, words):
        before = self.doc.get_state()
        self.text.insert(at, words)
        self.socket.send_bytes(create_update_message(self.doc.get_update(before)))


@pytest.fixture
def root(tmp_path):
    workspace = tmp_path / "ws"
    (workspace / "demo").mkdir(parents=True)
    (workspace / "demo" / "guide.md").write_text("# Guide\n", encoding="utf-8")
    return workspace


def server(root, **settings):
    settings = {"git_loop": False, "live_quiet": 0.2, **settings}
    return TestClient(create_app(Settings(root=root, **settings), JobManager(1)))


def wait(check, timeout=10.0):
    deadline = time.time() + timeout
    while not check():
        assert time.time() < deadline, "it did not happen"
        time.sleep(0.05)


def test_two_browsers_share_the_document_and_it_reaches_the_file(root):
    with server(root) as client:
        assert client.get("/api/file", params={"path": "demo/guide.md"}).json()["live"]
        with (
            client.websocket_connect("/live/demo/guide.md") as one,
            client.websocket_connect("/live/demo/guide.md") as two,
        ):
            alice, bob = Browser(one), Browser(two)
            alice.receive(lambda: str(alice.text) == "# Guide\n")
            bob.receive(lambda: str(bob.text) == "# Guide\n")
            alice.type(8, "Hello from Alice.\n")
            bob.receive(lambda: "Hello from Alice." in str(bob.text))
            bob.type(0, "<!-- Bob -->\n")
            alice.receive(lambda: str(alice.text).startswith("<!-- Bob -->"))
            path = root / "demo" / "guide.md"
            wait(lambda: path.read_text(encoding="utf-8") == "<!-- Bob -->\n# Guide\nHello from Alice.\n")
        assert client.app.state.live.rooms == {}  # the room ends with its last browser
        assert client.app.state.saver.waiting(root / "demo") == ["guide.md"]  # to be committed


def test_a_change_from_elsewhere_reaches_the_browsers(root):
    with server(root) as client:
        with client.websocket_connect("/live/demo/guide.md") as socket:
            browser = Browser(socket)
            browser.receive(lambda: str(browser.text) == "# Guide\n")
            time.sleep(0.05)
            (root / "demo" / "guide.md").write_text("# Guide\n\nPulled from GitHub.\n", encoding="utf-8")
            browser.receive(lambda: "Pulled from GitHub." in str(browser.text), most=200)


def test_a_reader_watches_but_cannot_edit(root):
    store = Store(hub_file(root))
    store.add_user("alice", "Alice", "alice@example.com", password=PASSWORD, admin=True)
    store.add_user("bob", "Bob", "bob@example.com", password=PASSWORD)
    with server(root, default_role="reader") as client:
        client.post("/auth/login", json={"login": "bob", "password": PASSWORD})
        assert not client.get("/api/file", params={"path": "demo/guide.md"}).json()["live"]
        with client.websocket_connect("/live/demo/guide.md") as socket:
            bob = Browser(socket)
            bob.receive(lambda: str(bob.text) == "# Guide\n")
            bob.type(0, "Vandalised. ")
            time.sleep(0.6)
            assert str(client.app.state.live.rooms["demo/guide.md"].text) == "# Guide\n"
        assert (root / "demo" / "guide.md").read_text(encoding="utf-8") == "# Guide\n"


def test_a_stranger_cannot_open_a_live_document(root):
    store = Store(hub_file(root))
    store.add_user("alice", "Alice", "alice@example.com", password=PASSWORD, admin=True)
    with server(root) as client:
        with pytest.raises(WebSocketDisconnect) as refused, client.websocket_connect("/live/demo/guide.md") as socket:
            socket.receive_bytes()
        assert refused.value.code == 4403
        with pytest.raises(WebSocketDisconnect), client.websocket_connect("/live/../outside.txt") as socket:
            socket.receive_bytes()


def test_live_edits_are_committed_in_the_editors_names(root):
    store = Store(hub_file(root))
    store.add_user("alice", "Alice Smith", "alice@example.com", password=PASSWORD, admin=True)
    with server(root) as client:
        client.post("/auth/login", json={"login": "alice", "password": PASSWORD})
        with client.websocket_connect("/live/demo/guide.md") as socket:
            alice = Browser(socket)
            alice.receive(lambda: str(alice.text) == "# Guide\n")
            alice.type(8, "Live.\n")
            wait(lambda: "Live." in (root / "demo" / "guide.md").read_text(encoding="utf-8"))
        client.post("/api/leave")
        assert git(root / "demo", "log", "-1", "--format=%an %s").strip() == "Alice Smith Edit guide.md"


def test_save_with_message_takes_in_what_was_just_typed(root):
    with server(root, live_quiet=60) as client:  # far longer than the test: only the checkpoint writes it
        with client.websocket_connect("/live/demo/guide.md") as socket:
            browser = Browser(socket)
            browser.receive(lambda: str(browser.text) == "# Guide\n")
            browser.type(8, "Just typed.\n")
            wait(lambda: "Just typed." in str(client.app.state.live.rooms["demo/guide.md"].text))
            assert client.post("/api/commit", json={"path": "demo", "message": "Checkpoint"}).is_success
        assert "Just typed." in git(root / "demo", "show", "HEAD:guide.md")


def test_a_browser_that_kept_an_earlier_rooms_document_is_refused_not_merged(root):
    # As across a restart of the server: the browser reconnects with its copy of the old room's document. Merged,
    # the text would be there twice; it is refused, and the browser opens the file again.
    from techwright.hub.live import STALE

    path = root / "demo" / "guide.md"
    with server(root) as client:
        with client.websocket_connect("/live/demo/guide.md") as socket:
            kept = Browser(socket)
            kept.receive(lambda: str(kept.text) == "# Guide\n")
        assert client.app.state.live.rooms == {}  # the room ended
        with client.websocket_connect("/live/demo/guide.md") as socket:
            kept.socket = socket
            socket.send_bytes(create_sync_message(kept.doc))
            with pytest.raises(WebSocketDisconnect) as closed:
                for _ in range(20):
                    message = socket.receive_bytes()
                    if message[0] == YMessageType.SYNC:
                        reply = handle_sync_message(message[1:], kept.doc)
                        if reply is not None:
                            socket.send_bytes(reply)
            assert closed.value.code == STALE
        with client.websocket_connect("/live/demo/guide.md") as socket:
            fresh = Browser(socket)
            fresh.receive(lambda: str(fresh.text) == "# Guide\n")
            fresh.type(8, "More.\n")
            wait(lambda: path.read_text(encoding="utf-8") == "# Guide\nMore.\n")
        assert path.read_text(encoding="utf-8").count("# Guide") == 1


def test_what_a_room_sends_a_closed_browser_is_dropped_not_an_error():
    import anyio

    from techwright.hub.live import Connection

    class Gone:
        sent = 0

        async def send_bytes(self, message):
            Gone.sent += 1
            raise RuntimeError('Cannot call "send" once a close message has been sent.')

    connection = Connection(Gone(), "demo/guide.md", None, True, None)

    async def twice():
        await connection.send(b"\x00\x02")  # the socket refuses: the connection is closed, quietly
        await connection.send(b"\x00\x02")  # and nothing more is tried

    anyio.run(twice)
    assert connection.closed and Gone.sent == 1
