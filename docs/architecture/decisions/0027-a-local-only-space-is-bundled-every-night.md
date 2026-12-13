---
title: "AD-27 A local-only space is bundled every night"
type: decision
control: none
status: accepted
---

# AD-27 A local-only space is bundled every night

## Context

Most spaces have a Git remote, which is their backup. A space may have none, such as personal notes on the
server. The server's own accounts file is in no repository at all.

## Decision

Every night the server makes a `git bundle` of each project with no remote, and copies its accounts file, into a
backup folder. The folder is set on the server, such as a NAS. The last 14 of each are kept. A space with a remote
is backed up by its remote.

## Consequences

Nothing is kept only on the server's disk. A bundle is restored with `git clone`. The backup folder must be on
another disk to be of use.
