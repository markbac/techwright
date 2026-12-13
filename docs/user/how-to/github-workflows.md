---
title: "Setting up the GitHub workflows"
type: how-to
topic: spaces
status: Draft
owner: markbac
review_due: 2027-06-30
---

# Setting up the GitHub workflows

techwright has four reusable GitHub Actions workflows for docs repositories. A docs repository can be a repository
of its own or a source repository with docs in folders. The workflows check pull requests and publish the site. They
also release approved documents and open an issue when reviews are due. A repository calls them with a few lines. In
each case, the server is optional.

| Workflow | Runs on | What it does |
| --- | --- | --- |
| `docs-check.yml` | pull requests | Runs `techwright check` and lint. Lint issues go to code scanning, and the section changes are posted as a comment |
| `docs-site.yml` | a push to `main` | Builds the site and publishes it to GitHub Pages |
| `docs-release.yml` | a document tag | Freezes the approved version and makes a GitHub Release with the files and their checksums |
| `docs-review-due.yml` | a weekly schedule | Keeps one issue listing the documents due for review |

## Before you start

- A docs repository on GitHub, or a source repository with docs in folders, with its `techwright.yml`.
- For GitHub Pages, Pages turned on in the repository's settings, with GitHub Actions as its source.

## Steps

1. Run `techwright init --workflows` in the repository's folder (see [Setting it up](#setting-it-up)).
1. Read the callers it wrote in `.github/workflows/`, and set the inputs you need (see [The reusable workflows](../reference/workflows.md)).
1. Commit them, and open a pull request that changes a page: the check runs and comments on it.
1. Merge it: the site is built and published.

### Setting it up

In the repository's folder, with its `techwright.yml`, run:

```bash
techwright init --workflows
```

It writes a caller for each workflow into `.github/workflows/`, and `.github/dependabot.yml`. A file that is there
already is kept. A new project can have them from the start with `techwright init --workflows`, and the site caller
is written only when the project has a site.

Each caller is short. This one checks pull requests:

```yaml
name: Docs check

on:
  pull_request:
  workflow_dispatch:

permissions:
  contents: read
  pull-requests: write
  security-events: write

jobs:
  docs:
    uses: markbac/techwright/.github/workflows/docs-check.yml@v0
```

`@v0` is techwright's major tag. It moves to each new 0.x release, so the callers get fixes without a change. To
choose when to move instead, pin a full version, such as `@v0.2.0`, and Dependabot proposes each new one.

### In a source repository

In a source repository, with its docs in spaces beside the code, `init --workflows` writes a check caller for each
space. Each caller is filtered to the space's folder, so a change to the code does not run the docs checks:

```yaml
on:
  pull_request:
    paths:
      - "design/**"
      - "techwright.yml"
      - "doc-numbers.yml"

jobs:
  docs:
    uses: markbac/techwright/.github/workflows/docs-check.yml@v0
    with:
      space: design
```

The code's own CI should ignore the docs folders in the same way, with `paths-ignore`. A document's Release is not
marked as the repository's latest, so the code's release stays the latest.

### Pages under a sub-path

GitHub Pages publishes one site for each repository. When the repository's code already publishes its own site, the
docs site can go under a folder of it. Set `pages-path`:

```yaml
jobs:
  docs:
    uses: markbac/techwright/.github/workflows/docs-site.yml@v0
    with:
      pages-path: docs
```

The built site is then kept as an artifact named `docs-site-docs`, rather than published. The code's own Pages
workflow downloads it with `actions/download-artifact` into `docs/` of its site, then publishes both together.

The approved versions of each document can be published too. With `pages-branch: gh-pages`, `docs-release` adds the
site as it was at each document tag under `/<number>/v<version>/` of that branch.

### Releases and the server

techwright's server, when it approves a document, makes the GitHub Release itself. `docs-release` sees that the
Release has its files and does nothing more. Without a server, approve with `techwright approve` and push the tag.
The workflow then freezes the version and makes the Release.

### The server without polling

The server is reached on the home network or a virtual private network (VPN), so GitHub cannot call it. It fetches each repository about once
a minute instead. A relay can forward GitHub's webhook to the server instead. One example is a Cloudflare Tunnel with
one public hostname that routes only the path `/hooks/github`. A push then reaches the server's open pages at once.

1. On the repository, or on the GitHub App, add a webhook for push events. Its URL is the relay's address with the
   path `/hooks/github`. Use content type `application/json` and a long random secret.
2. Give the server the same secret in `TECHWRIGHT_WEB_GITHUB_WEBHOOK_SECRET`.

The server checks each delivery's signature against the secret and refuses any other delivery. With a secret set,
it still fetches each repository every ten minutes, in case a delivery is lost. The relay must forward only
`/hooks/github`, never the rest of the server.

### Gitea and Forgejo

Gitea and Forgejo Actions run GitHub's workflow syntax, so the workflows run there too, with these limits:

- Use the full address in `uses:`, such as `https://github.com/markbac/techwright/.github/workflows/docs-check.yml@v0`,
  or mirror techwright to the server.
- Code scanning and the pull request comment are GitHub's own, so the workflow skips them when it runs elsewhere.
- `docs-site` publishes to GitHub Pages only. Elsewhere, set `pages-path` and publish the artifact with the server's
  own pages tool.
- The images come from `ghcr.io`, which needs the runner to reach the internet. Otherwise, set `runtime.image` to a
  mirror.

These workflows are tested on GitHub. They have not been run on Gitea or Forgejo.
