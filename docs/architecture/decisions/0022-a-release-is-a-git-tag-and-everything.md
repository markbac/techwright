---
title: "AD-22 A release is a Git tag, and everything else is read back from the tags"
type: decision
control: none
status: accepted
---

# AD-22 A release is a Git tag, and everything else is read back from the tags

## Context

a controlled document needs a version, a record of who approved it, a revision history, frozen files and a library. These could be kept in the server's database, in front matter, or in Git. A document may live in a docs repository or beside code, on GitHub or not. GitHub never lets a pull request's author approve it.

## Decision

Approve tags the approving commit `<document_number>/v<MAJOR.MINOR.PATCH>` with an annotated tag. Its trailers record the approver, the page, the code version and the level. The revision history, `techwright releases` and the library read the tags; nothing else keeps a list. The level is suggested from `techwright diff`'s section changes, and the approver confirms it. A change is merged by Approve: on GitHub through its pull request, recorded as a comment there, else on the server. Review comments live where the review is: a pull request's threads, or a review file in the branch, anchored to sections and quotes. Frozen files are built once from the tag, with checksums, and published as a GitHub Release or committed. In a source repository, Approve merges only pull requests that touch only docs, as the GitHub App, which the ruleset lets bypass required reviews.

## Consequences

the history survives without the server; a clone has it all, and CI can build the revision history from tags (with `fetch-depth: 0`). A tag pushed by hand counts as a release, so tag pushes should be limited to the server or maintainers. Front matter `version` and `status` follow the tags but are not the record. The wording-only threshold is a heuristic. On GitHub, branch protection must not require reviews, except where the App is a bypass actor. Frozen files committed to a repository add to its size; large ones belong in Git Large File Storage.
