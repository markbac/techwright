---
title: "AD-17 Wiki links name pages, and the index is a cache beside the files"
type: decision
control: none
status: accepted
---

# AD-17 Wiki links name pages, and the index is a cache beside the files

## Context

a wiki needs links that read naturally and survive moves, search by section, and backlinks. It also needs to keep plain files in Git as the only record, and the same links in every output.

## Decision

`[[...]]` is a link unless it is one of the fourteen directives in capitals. A link names a page by file name or title within its space, or by path when names clash. `wiki.py` resolves links the same way for documents, sites, lint and the web page. The web page's index is `.techwright/index.sqlite`, a file of its own beside the accounts. It holds pages, sections (SQLite FTS5, split by the same parser as `techwright diff`), links, tags and tasks, and is updated on save and every half minute. Backlinks are resolved when asked for, from the links stored by name, so a page added or renamed later is found.

## Consequences

links read like prose, and renaming a page updates only the links that would break. The index can be deleted and rebuilt without loss, and is never backed up. A link by title follows the title, so editing a first heading can change what links find; lint reports the links that break.
