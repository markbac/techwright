---
title: "AD-15 A change is a Git worktree, and edits are committed when they go quiet"
type: decision
control: none
status: accepted
---

# AD-15 A change is a Git worktree, and edits are committed when they go quiet

## Context

several people edit a space at once, changes need branches for review, and a project folder is one working tree. Committing every save would make history unreadable; committing only by hand would lose work.

## Decision

a change is a branch `docs/<space>/<change>` checked out in a worktree under `.techwright/changes`, addressed on the page as `project~change`. The server records who saved which file. It commits a worktree's edited files, and only those, about two minutes after the last edit, with the person who edited most as author. It pushes to GitHub with that person's token, kept from their sign-in. It fetches every minute and merges without rewriting history, leaving a clash undone and telling the editors.

## Consequences

several changes can be open at once without disturbing the main branch, and commits are few and readable. Code beside the docs is never committed by the page. The tokens sit in the server's accounts file, so that file and its backups need protecting. A clash needs Git by hand, until live editing merges by section.
