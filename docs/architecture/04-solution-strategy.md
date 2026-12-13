---
title: "4 Solution strategy"
control: none
---

# 4 Solution strategy

The few decisions that shape the rest. Chapter 9 has the reasons for each.

## Principles

1. **Delegate, do not reimplement.** Pandoc writes the documents, Structurizr draws the views, MkDocs and Astro build the sites, Vale and markdownlint check prose. techwright prepares their input, runs them and checks their output.
1. **Tools in one container.** Every program that is not Python runs in the tool image, started fresh for each step, as the calling user, with only the folders it needs.
1. **Configuration is checked, not guessed.** `techwright.yml` is validated key by key, and a mistake is an error that names its place.
1. **Fail loudly and precisely.** A broken diagram, view or tool stops the step with the file, the line and the tool's message. `--keep-going` collects them.
1. **Own files only.** techwright writes its own files (outputs, caches, generated pages, navigation) and records them, and leaves everything else as it found it.

## The server

1. **Git is the store.** The server adds live editing, roles and document control around files in Git
   repositories, and keeps only people, roles and notifications in its own database.
1. **One process, for a team.** One server process with SQLite serves up to about 20 people at once, on the home
   network or a VPN.
1. **Configuration, not code.** Blueprints, control levels and the reusable workflows configure what techwright
   already does, so a space needs no code of its own.
