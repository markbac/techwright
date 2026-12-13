---
title: "Start and finish a change"
type: how-to
topic: web
status: Draft
owner: markbac
review_due: 2027-06-30
---

# Start and finish a change

Make edits on a branch of their own, so they can be reviewed before they reach the main branch.

## Before you start

- The `author` role in the space.
- A project whose remote is reachable, if others are to see the change on GitHub.

## Steps

1. Choose **Start a change** in the **Changes** tab, or on the project's menu in the file tree, and name it, such as `pump limits`.
1. Open the change under the project, and edit its files. Everyone who opens the change edits the same files.
1. Save a checkpoint with **Save with message**, when you want one in the history.
1. For a controlled document, request a review: see [Review a change](review.md).
1. When the change is merged, close it from its menu.

## Check it worked

The change's branch, `docs/<space>/<change>`, has your commits, and the main branch does not:

```bash
git log --oneline main..docs/procedures/pump-limits
```

[Changes](../reference/web.md#changes) says how a change is kept, as a Git worktree.
