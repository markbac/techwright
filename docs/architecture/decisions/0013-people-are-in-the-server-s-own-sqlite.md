---
title: "AD-13 People are in the server's own SQLite file, roles come from the file and the server"
type: decision
control: none
status: accepted
---

# AD-13 People are in the server's own SQLite file, roles come from the file and the server

## Context

approval, history and live editing need named people, and one shared password names no one. Pages must stay plain files in Git.

## Decision

`techwright web` keeps accounts, sessions, granted roles and notifications in `.techwright/hub.sqlite` in the workspace, with the standard library's SQLite and scrypt. A space's roles come from its `techwright.yml` and from what an admin grants on the server, and the higher one counts. With no accounts, the server is in single-user mode, on this computer only. GitHub sign-in uses a GitHub App's web flow, so the App can later act as the person for pushes.

## Consequences

no new dependency and no database server. Roles can travel with a repository, or be changed at once without a commit. A server on a home network still signs people in with GitHub, as the browser makes the round trip. Moving a server means moving its workspace, which holds the file.
