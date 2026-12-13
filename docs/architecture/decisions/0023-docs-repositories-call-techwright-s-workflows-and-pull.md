---
title: "AD-23 Docs repositories call techwright's workflows, and pull its images by hash"
type: decision
control: none
status: accepted
---

# AD-23 Docs repositories call techwright's workflows, and pull its images by hash

## Context

every docs repository needs the same checks, site, releases and review reminders. Copying the workflows into each would leave them to drift. The tool image takes up to half an hour to build, which a CI run should not pay. The server is not reachable from GitHub, so it polls.

## Decision

techwright ships reusable workflows. Its command `init --workflows` writes short callers for them, pinned to the moving major tag v0. What the workflows need to know comes from `techwright ci`, so their YAML stays short and tested. The project's CI publishes the images to the GitHub Container Registry, tagged by the hash of their definition. The runtime pulls the image with the hash it needs. It builds the image only when the registry does not have it. A relay may forward GitHub's push webhook to the server, checked by its secret.

## Consequences

a fix to a workflow reaches every docs repository at the next release, and a repository that wants control pins a full version and lets Dependabot move it. CI runs pull an image rather than build it. The images are public. Gitea and Forgejo run the workflows without code scanning, the comment or Pages, and that has not been tested. Polling stays the fallback, at ten minutes when a webhook is set.
