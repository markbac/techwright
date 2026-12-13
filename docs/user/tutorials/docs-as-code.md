---
title: "Docs as code in a source repository"
type: tutorial
topic: spaces
status: Draft
owner: markbac
review_due: 2027-06-30
---

# Docs as code in a source repository

This tutorial adds a user guide and an architecture to a code repository, as spaces of their own, and checks them on
every pull request. techwright's own repository is set up this way.

## What you will build

By the end, you will have two spaces in your repository, `docs/user` with the Diátaxis blueprint and
`docs/architecture` with arc42. You will also have the GitHub workflows that check them.

## Steps

1. In the repository's folder, make the two folders from their blueprints:

    ```bash
    techwright init docs/user --blueprint diataxis -y
    techwright init docs/architecture --blueprint arc42 -y
    ```

1. `init` also wrote a project of its own in each folder: remove its `techwright.yml`, `.gitignore` and
   `docs/overview.md` there. Then name the folders as spaces in a `techwright.yml` at the top of the repository:

    ```yaml
    spaces:
      user:
        path: docs/user
        blueprint: diataxis
        control: light
      architecture:
        path: docs/architecture
        blueprint: arc42
        control: controlled
    ```

1. Run `techwright generate`, then `techwright lint docs`. Lint now checks each page against its space's
   blueprint and control level, and the coverage pages show what is still to write.
1. Write the callers of the GitHub workflows, one check for each space:

    ```bash
    techwright init --workflows
    ```

1. Commit, push and open a pull request that changes a page of `docs/user`. Only that space's check runs, and it
   comments on the pull request with the sections that changed.

You now have docs beside the code, checked like the code. [Spaces, blueprints and control](../explanation/spaces.md)
explains the parts, and [Setting up the GitHub workflows](../how-to/github-workflows.md) has the rest of the
workflows.
