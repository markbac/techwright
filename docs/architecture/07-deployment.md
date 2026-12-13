---
title: "7 Deployment"
control: none
---

# 7 Deployment

techwright runs on an author's computer, on a server for a team, and in CI. The deployment views are written from
the model.

[[INCLUDE: generated/deployment.md]]

## The server

`deploy/web` runs `techwright web` with Docker Compose. The workspace, backups and the server's home folder are
folders on the host. The server reaches the Docker Engine of the host to run the tool image. A reverse proxy serves
it under a name on the home network.

## CI

The reusable workflows install techwright with pip and pull the tool image from the GitHub Container Registry by the
hash of its definition. They build it only when the registry does not have it.
