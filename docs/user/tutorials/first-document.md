---
title: "Your first document"
type: tutorial
topic: documents
status: Draft
owner: markbac
review_due: 2027-06-30
---

# Your first document

This tutorial takes you from nothing installed to a Word document and a web page built from Markdown. It takes
about half an hour, most of it while the tools download.

## What you will build

By the end, you will have a project with a `techwright.yml`, a first page, and that page built into Word and HTML.
You will also have checked its writing with lint.

## Steps

1. Install techwright and its tools, as [Installation](../how-to/install.md) says, and run `techwright doctor`.
   Every line it prints should start with `ok`.
1. Start a project in a new folder:

    ```bash
    techwright init pumps --name "Pump manuals" -y
    cd pumps
    ```

    It writes `techwright.yml`, `docs/overview.md` and the `.gitignore` lines for what it builds.

1. Open `docs/overview.md` in your editor and write a few paragraphs under its heading. Add a list and a table.
1. Build it:

    ```bash
    techwright build
    ```

    The Word file and the HTML page are in `build/`. Open the Word file: its title comes from the page's front matter.

1. Check the writing:

    ```bash
    techwright lint docs
    ```

    Each line names a file, a line and a rule. Fix one, and run it again.

You now have a project that builds. [Writing a document](writing-a-document.md) goes on from here, and
[Projects](../reference/projects.md) lists every setting of `techwright.yml`.
