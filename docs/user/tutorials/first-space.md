---
title: "Your first space in the browser"
type: tutorial
topic: web
status: Draft
owner: markbac
review_due: 2027-06-30
---

# Your first space in the browser

This tutorial runs `techwright web` on your own computer and edits a page in the browser. It shows how live edits
become Git commits.

## What you will build

By the end, you will have a workspace with one project, a page edited in the browser, and the commits the server
made from your edits.

## Steps

1. Install the server's extra packages, in techwright's virtual environment:

    ```bash
    pip install -e ".[web]"
    ```

1. Make a workspace with a project in it, from the project of [Your first document](first-document.md) or a new one:

    ```bash
    mkdir workspace
    techwright init workspace/pumps --name "Pump manuals" -y
    git -C workspace/pumps init -b main
    ```

1. Start the server, and open <http://127.0.0.1:8888>:

    ```bash
    techwright web --root workspace
    ```

    With no accounts, it is in single-user mode: you are signed in as your `git config` name.

1. Open `docs/overview.md` in the file tree. Type a sentence. The preview beside the editor follows what you type.
1. Open the same page in a second browser tab, and type in one of them. The other tab shows the edit at once: this
   is live editing.
1. Wait two minutes, then look at the history:

    ```bash
    git -C workspace/pumps log --oneline
    ```

    The server committed the page in your name when the edits went quiet.

You now have a space that saves itself to Git. [How live editing becomes Git commits](../explanation/live-editing.md)
says why it works this way, and [techwright web](../reference/web.md) covers accounts, roles and settings.
