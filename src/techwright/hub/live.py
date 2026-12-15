"""Live editing: everyone with a file open edits one shared document, kept in Yjs's format.

Each open file is a room: a pycrdt document whose text, ``text``, starts as the file's. The browsers speak
Yjs's sync protocol over a WebSocket, so every keystroke reaches the others at once, with their cursors and
names. The server writes the document back to its file when it has been quiet for a moment, and records who
changed it, so the commits name them. A change to the file from elsewhere (a pull, a restore, a build) is
merged into the document as an edit, so the editors see it. A room ends when its last editor leaves.

Each room has an epoch of its own, in the document's ``meta`` map. A browser that kept an earlier room's document,
as across a restart of the server or after its room ended, would send all of it to the new room, and the text
would be there twice. Its update carries the earlier epoch, so it is refused, and the browser opens the file again.
"""

from __future__ import annotations

import difflib
import logging
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

import anyio
from pycrdt import Channel, Doc, Map, Text, YMessageType, YSyncMessageType, read_message
from pycrdt.websocket import YRoom

from .store import User

logger = logging.getLogger(__name__)

QUIET = 1.5  # seconds with no edits before a document is written to its file
TICK = 0.5  # seconds between looks at the rooms
STALE = 4409  # the close code for a browser whose document is an earlier room's: it opens the file again


class Connection(Channel):
    """One browser in a room. A reader's edits are refused; an editor's are recorded, to name them in commits."""

    def __init__(self, websocket, path: str, user: User, can_edit: bool, room: Room) -> None:
        self.websocket, self._path, self.user, self.can_edit, self.room = websocket, path, user, can_edit, room
        self.lock = anyio.Lock()
        self.closed = False  # once closed, what the room still sends this browser is dropped

    @property
    def path(self) -> str:
        return self._path

    async def send(self, message: bytes) -> None:
        async with self.lock:
            if self.closed:
                return
            try:
                await self.websocket.send_bytes(message)
            except Exception:  # the browser went, or the socket was closed as stale, as the room sent to it
                self.closed = True

    async def recv(self) -> bytes:
        return bytes(await self.websocket.receive_bytes())

    async def __anext__(self) -> bytes:
        while True:
            try:
                message = await self.recv()
            except Exception:
                self.closed = True
                raise StopAsyncIteration() from None
            edit = len(message) > 1 and message[0] == YMessageType.SYNC and message[1] in (
                YSyncMessageType.SYNC_STEP2, YSyncMessageType.SYNC_UPDATE)  # fmt: skip
            if edit and not self.can_edit:
                continue  # a reader's edit: dropped, so it reaches no one
            if edit and _epoch(message) not in (None, self.room.epoch):
                logger.info(f"{self._path}: a page still had it from before the server started, so it reloads the "
                            "file instead of merging that old copy")  # fmt: skip
                self.closed = True
                try:
                    await self.websocket.close(code=STALE)
                except Exception:  # gone already
                    pass
                raise StopAsyncIteration()
            if edit:
                self.room.editors[self.user.id] = self.user
            return message


@dataclass
class Room:
    path: str  # below the workspace
    file: Path
    yroom: YRoom
    written: str  # the text last written to, or read from, the file
    stamp: float  # the file's modification time then
    changed: float = 0.0  # when the document was last seen to change, by monotonic time; 0 when it is as written
    editors: dict[int, User] = field(default_factory=dict)  # who edited since the last write
    seen: str = ""  # the text at the last look, to tell when edits stop
    epoch: str = ""  # this room's own, in the document's meta map

    @property
    def text(self) -> Text:
        return self.yroom.ydoc.get("text", type=Text)


class Live:
    """The rooms of the open files, and the loop that keeps them and their files in step."""

    def __init__(self, written: Callable[[Path, list[User]], None], quiet: float = QUIET) -> None:
        self.rooms: dict[str, Room] = {}
        self.written = written  # called with a file and its editors after the document is written to it
        self.quiet = quiet
        self.lock = anyio.Lock()
        self.group = None

    async def start(self) -> None:
        self.group = anyio.create_task_group()
        await self.group.__aenter__()
        self.group.start_soon(self._loop)

    async def stop(self) -> None:
        for room in list(self.rooms.values()):
            self._write(room)
            await room.yroom.stop()
        self.rooms.clear()
        if self.group is not None:
            self.group.cancel_scope.cancel()
            await self.group.__aexit__(None, None, None)
            self.group = None

    async def room(self, path: str, file: Path) -> Room:
        async with self.lock:
            if path not in self.rooms:
                text = file.read_text(encoding="utf-8") if file.is_file() else ""
                doc = Doc()
                doc["text"] = Text(text)
                epoch = uuid.uuid4().hex
                doc["meta"] = Map({"epoch": epoch})
                room = Room(path, file, YRoom(ydoc=doc, log=logger), text, _stamp(file), seen=text, epoch=epoch)
                await self.group.start(room.yroom.start)
                self.rooms[path] = room
            return self.rooms[path]

    async def serve(self, websocket, path: str, file: Path, user: User, can_edit: bool) -> None:
        """A browser's WebSocket in the file's room, until it goes."""
        room = await self.room(path, file)
        try:
            await room.yroom.serve(Connection(websocket, path, user, can_edit, room))
        finally:
            async with self.lock:
                if not room.yroom.clients and self.rooms.get(path) is room:
                    self._write(room)
                    del self.rooms[path]
                    await room.yroom.stop()

    async def flush(self, folder: Path) -> None:
        """Write every live document of a folder to its file now, as before a commit."""
        for room in list(self.rooms.values()):
            if room.file == folder or folder in room.file.parents:
                room.seen = room.text.to_py()
                self._write(room)

    def people(self, path: str) -> list[dict]:
        """Who is in a file's room, from what their browsers say about themselves."""
        room = self.rooms.get(path)
        if room is None:
            return []
        states = room.yroom.awareness.states.values()
        return [state["user"] for state in states if isinstance(state, dict) and isinstance(state.get("user"), dict)]

    # --- the document and its file -------------------------------------------------------------

    async def _loop(self) -> None:
        while True:
            await anyio.sleep(TICK)
            for room in list(self.rooms.values()):
                try:
                    self._step(room)
                except Exception:  # one bad file must not stop the others
                    logger.exception("Live editing of %s failed", room.path)

    def _step(self, room: Room) -> None:
        text = room.text.to_py()
        if text != room.seen:  # edited since the last look
            room.seen, room.changed = text, time.monotonic()
        if room.changed and time.monotonic() - room.changed >= self.quiet:
            self._write(room)
        elif not room.changed and _stamp(room.file) != room.stamp:
            self.merge(room)

    def _write(self, room: Room) -> None:
        text = room.text.to_py()
        room.changed = 0.0
        if text == room.written:
            return
        room.file.parent.mkdir(parents=True, exist_ok=True)
        room.file.write_text(text, encoding="utf-8", newline="")
        room.written, room.stamp = text, _stamp(room.file)
        editors, room.editors = list(room.editors.values()), {}
        self.written(room.file, editors)

    def merge(self, room: Room) -> None:
        """The file changed elsewhere: bring the change into the document as edits, which reach every browser."""
        room.stamp = _stamp(room.file)
        try:
            new = room.file.read_text(encoding="utf-8")
        except OSError:
            return  # gone: the document stays, and is written back when next edited
        if new == room.written:
            return
        old = room.text.to_py()
        with room.yroom.ydoc.transaction():
            for tag, i1, i2, j1, j2 in reversed(difflib.SequenceMatcher(None, old, new, autojunk=False).get_opcodes()):
                if tag in ("replace", "delete"):
                    del room.text[i1:i2]
                if tag in ("replace", "insert"):
                    room.text.insert(i1, new[j1:j2])
        room.written, room.seen, room.changed = new, room.text.to_py(), 0.0


def _epoch(message: bytes) -> str | None:
    """The room epoch an update from a browser carries, if it carries one: only a document of another room does,
    since a browser never sends the server what the server's room already has."""
    try:
        update = read_message(message[2:])
        scratch = Doc()
        scratch.apply_update(update)
        value = scratch.get("meta", type=Map).get("epoch")
    except Exception:  # not one to read: left to the room
        return None
    return str(value) if value else None


def _stamp(file: Path) -> float:
    try:
        return file.stat().st_mtime
    except OSError:
        return 0.0
