---
title: "AD-31 The hub is part of techwright"
type: decision
control: none
status: accepted
---

# AD-31 The hub is part of techwright

## Context

The proposal named the server py-doc hub, a package and command of their own. The toolset was then renamed
techwright, and the server already was `techwright web`.

## Decision

The hub's features are part of techwright: the package `techwright.hub` and the server `techwright web`. There is
no command of its own.

## Consequences

There is one package to install and one server to run. The issues of the hub keep their old name.
