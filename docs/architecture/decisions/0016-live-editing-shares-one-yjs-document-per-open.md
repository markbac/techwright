---
title: "AD-16 Live editing shares one Yjs document per open file, and the file stays the store"
type: decision
control: none
status: accepted
---

# AD-16 Live editing shares one Yjs document per open file, and the file stays the store

## Context

several people must edit the same page at once (decision 5 of the hub), and pages must stay plain files in Git.

## Decision

each open file is a room of pycrdt-websocket, made from the file's text; browsers sync with Yjs, y-websocket and y-codemirror.next. The server checks the room's text every half second. It writes the text to the file a moment after it stops changing, recording which editors sent edits so the commit names them. A change to the file from elsewhere is merged into the document as a minimal edit. A reader's connection drops their edits. Nothing of a room is kept once its last editor leaves: the file is the only store.

## Consequences

no database, and Git, builds and previews read ordinary files. A server restart loses at most the last moment of typing, which is written on a clean stop. A change from elsewhere while people are typing waits until the room is quiet. The web server needs WebSockets through any proxy in front of it.
