---
title: "9 Architecture decisions"
control: none
---

# 9 Architecture decisions

Each decision has a record of its own in `decisions/`, with its context and consequences. The index below is
written from that folder.

[[INCLUDE: generated/decisions.md]]

## The decisions of the hub

The hub (#240) settled 28 decisions before any work began. Each is recorded here:

| Hub decision | Recorded in |
|---|---|
| Live editing, 15 Phase 1, 17 Scale, 18 Live files | [AD-16](decisions/0016-live-editing-shares-one-yjs-document-per-open.md) |
| 1 Sign-in, 3 Access, 16 Single-user mode | [AD-13](decisions/0013-people-are-in-the-server-s-own-sqlite.md) |
| 2 GitHub integration | [AD-24](decisions/0024-a-github-app-acts-for-the-signed-in-user.md) |
| 4 Reach | [AD-25](decisions/0025-the-server-polls-and-a-relay-is-optional.md) |
| 5 Co-editing branches, 6 Commits | [AD-15](decisions/0015-a-change-is-a-git-worktree-and-edits.md) |
| 7 Attachments | [AD-26](decisions/0026-attachments-sit-beside-the-page.md) |
| 8 Approval, 9 Versions, 11 Release formats, 22 Approval in source repositories, 23 Document and code versions, review comments, the portal | [AD-22](decisions/0022-a-release-is-a-git-tag-and-everything.md) |
| 10 Document numbers | [AD-21](decisions/0021-document-control-is-a-level-per-folder-enforced.md) |
| 12 Import | No record: Word and PowerPoint import were there already |
| 13 Search, link syntax | [AD-17](decisions/0017-wiki-links-name-pages-and-the-index-is.md) |
| 14 Backups | [AD-27](decisions/0027-a-local-only-space-is-bundled-every-night.md) |
| 19 Notifications | [AD-28](decisions/0028-notifications-in-the-page-and-by-ntfy.md) |
| 20 Tracking | No record: how the work was planned, not how techwright is built |
| 21 Docs as code | [AD-29](decisions/0029-a-space-can-be-folders-of-a-source-repository.md) |
| 24 Editor packaging | [AD-14](decisions/0014-the-editor-is-codemirror-6-bundled-into-the.md) |
| 25 Phones and tablets | [AD-30](decisions/0030-phones-read-and-make-small-edits.md) |
| 26 Releases of techwright | [AD-23](decisions/0023-docs-repositories-call-techwright-s-workflows-and-pull.md) |
| 27 Requirements, blueprints | [AD-18](decisions/0018-a-blueprint-is-a-folder-of-plain-files.md) |
| 28 Name | [AD-31](decisions/0031-the-hub-is-part-of-techwright.md) |
