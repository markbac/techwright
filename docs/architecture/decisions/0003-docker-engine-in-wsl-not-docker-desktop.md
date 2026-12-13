---
title: "AD-03 Docker Engine in WSL, not Docker Desktop"
type: decision
control: none
status: accepted
---

# AD-03 Docker Engine in WSL, not Docker Desktop

## Context

Docker Desktop needs a licence in larger companies and adds a layer that changes file paths and permissions.

## Decision

on Windows, Docker Engine runs in an Ubuntu or Debian WSL 2 distribution, installed by `techwright setup`.

## Consequences

no licence question and Linux file semantics. techwright must translate paths and keep the distro running while a long-lived container needs it.
