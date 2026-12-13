---
title: "AD-21 Document control is a level per folder, enforced by lint and the register"
type: decision
control: none
status: accepted
---

# AD-21 Document control is a level per folder, enforced by lint and the register

## Context

phase 5 adds document control to spaces that need it, and not to personal notes. Before it, `status` and `version` were free text, the front matter and the code used two names for the document number, and `doc-numbers.yml` only gave numbers out. The server can see every project of its workspace, but each repository's register sees only its own.

## Decision

`control:` sets a level (`none`, `light`, `controlled`) for a folder, as `blueprint:` does, and the deepest folder wins. The checks are three lint rules (`DOC015` to `DOC017`) in `control.py`, not structure rules, because they read dates against today and numbers against the register. The control fields stay in the front matter's `extra`, so outputs get them as before. `document_number` is the one name, with the old spellings read as aliases. The register check matches numbers. It does not need the register to name the file, because legacy entries name a build file. The server reads every project daily for review dates and numbers in two projects, and tells people through the existing notifications.

## Consequences

a space opts in with one line, and CI enforces it with `techwright lint --strict` and `techwright register`. A page opts out with `control: none`. An owner is matched to a user by login, name or email, so an owner who is not a user gets no reminder (the server logs how many). Review, approval and releases build on these fields ([AD-22](0022-a-release-is-a-git-tag-and-everything.md)).
