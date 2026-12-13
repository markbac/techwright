---
title: "Review a change"
type: how-to
topic: document control
status: Draft
owner: markbac
review_due: 2027-06-30
---

# Review a change

Ask for a review of a change, comment on its pages, and resolve the comments.

## Before you start

- A change with the edits to review (see [Start and finish a change](start-a-change.md)).
- On GitHub: the project's remote on GitHub, and you signed in with GitHub. Elsewhere, nothing more.

## Steps

1. Choose **Request review…** on the change's menu. On GitHub it opens the change's pull request. Elsewhere it
   starts a review file in the change's branch.
1. Reviewers open the page, and its **Review** tab beside the editor.
1. To comment, select the text in the page and choose **Comment on the selection…**. The comment is anchored to its
   section and the words it quotes.
1. Reply to a comment in the Review tab, and mark it resolved when it is dealt with.
1. When every comment is resolved, an approver approves the page: see
   [Approve and release a document](approve-and-release.md).

## Check it worked

The page's status is `In review`. On GitHub, the comments are on the pull request too. Elsewhere, they are in
`.reviews/<branch>.yml` in the branch. [Review](../reference/document-control.md#review) has the file's format.
