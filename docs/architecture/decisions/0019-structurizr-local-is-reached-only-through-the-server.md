---
title: "AD-19 Structurizr Local is reached only through the server, and the DSL is read for lines but never parsed for meaning"
type: decision
control: none
status: accepted
---

# AD-19 Structurizr Local is reached only through the server, and the DSL is read for lines but never parsed for meaning

## Context

authors arrange C4 views in Structurizr Local, which hard-codes its addresses at the root (`/static`, `/workspace/1`, `/api`) and has no sign-in of its own. A hub server must not publish a port per workspace or let a page that is not its own act with a user's sign-in. Editor findings, links and the model diff need lines and identifiers, which the JSON export does not carry.

## Decision

the server starts one Local per workspace. In a container it reaches Local on its own engine network, by container name; otherwise Local takes a free port of 127.0.0.1. The server passes requests on under `/c4/<key>/`, moving Local's root addresses under that prefix. The key is a random token given to whoever starts or joins the session, and it alone lets a request through. Local's pages are served with a CSP `sandbox` (an opaque origin, no cookies sent, in-memory stand-ins for its storage), so they never act as the site. A saved `workspace.json` is noticed by its modification time and committed as the arranging user's edit. Meaning still comes only from `structurizr-cli` ([AD-04](0004-structurizr-cli-reads-the-dsl-structurizr-local-draws.md)). techwright's own reading of the DSL (`c4/dsl.py`) only finds where elements and relationships are defined and which files are included. That is enough to place findings, resolve `[[c4:…]]` and match elements across versions by identifier.

## Consequences

no port, no extra host and no change to sign-in for arranging, and one Local serves everyone arranging a workspace. The address rewriting depends on how Local writes its pages, so a new Local version is checked before its digest is locked. A DSL construct the line reader does not know places its findings at line 1 rather than failing. Reading an old version for the diff runs the CLI on a copy from `git archive`, cached by commit.
