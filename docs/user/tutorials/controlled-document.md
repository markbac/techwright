---
title: "A controlled document from draft to release"
type: tutorial
topic: document control
status: Draft
owner: markbac
review_due: 2027-06-30
---

# A controlled document from draft to release

This tutorial takes one controlled document through its life on the server: a change, a review, an approval and a
frozen release in the library.

## What you will build

By the end, you will have version 1.0.0 of a numbered document. It will be approved, tagged in Git, and frozen
as Word and PDF files with checksums in the library.

## Steps

1. In a project of `techwright web`, give a folder the controlled level, in the project's `techwright.yml`:

    ```yaml
    spaces:
      procedures:
        path: procedures
        control: controlled
    ```

1. Add a page, `procedures/replace-battery.md`, with the fields a controlled document needs:

    ```yaml
    ---
    title: Replace the battery
    document_number: SN-PR-001
    status: Draft
    owner: you
    approvers: [you]
    review_due: 2027-06-30
    ---
    ```

    Add the number to the register with `techwright register --add`.

1. Choose **Start a change** on the project's menu, name it `first issue`, and write the procedure in the change.
1. Choose **Request review…** on the change. The page's status becomes `In review`, and the **Review** tab opens.
1. Select a sentence and choose **Comment on the selection…**. Reply to it, and mark it resolved.
1. Choose **Approve…** on the page. It suggests version 1.0.0. Approve it.
1. Open **Library** at the top of the page. The document is there, at 1.0.0, with its Word and PDF files.

You now have an approved, released document. [Versions and frozen releases](../explanation/versions-and-releases.md)
explains what was recorded, and [Document control](../reference/document-control.md) lists every field and rule.
