---
title: "Approve and release a document"
type: how-to
topic: document control
status: Draft
owner: markbac
review_due: 2027-06-30
---

# Approve and release a document

Approve a controlled document, so it gets its next version, a release tag and frozen files.

## Before you start

- The `approver` role in the space. The author may approve their own document.
- The page under the `controlled` level, with its `document_number` in `doc-numbers.yml`.

## Steps

1. Open the page, in its change or on the main branch, and choose **Approve…** on its menu or in the Review tab.
1. Read the suggested level and version, and the reasons for them. Choose another level if it is wrong.
1. Approve it. The change is merged, the page's version and status are set, and the commit is tagged
   `<number>/v<version>`.
1. Wait for the release job: it builds the frozen files, and publishes them as a GitHub Release or a commit.
1. Without the server, do the same on the command line, then push the tag:

    ```bash
    techwright approve docs/procedures/replace-battery.md
    git push origin main "SN-PR-001/v1.0.0"
    techwright release docs/procedures/replace-battery.md --commit
    ```

## Check it worked

`techwright releases` on the page lists the new version, and **Library** shows it with its files.
`techwright release --verify` checks their checksums.
