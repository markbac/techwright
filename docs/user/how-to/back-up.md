---
title: "Back up a local-only space"
type: how-to
topic: web
status: Draft
owner: markbac
review_due: 2027-06-30
---

# Back up a local-only space

Keep a copy of a space that has no Git remote, and of the server's accounts, somewhere other than the server.

## Before you start

- A folder on another disk or a NAS that the server can write to.
- The server's settings: its command line, or `.env` for the Docker server.

## Steps

1. Start the server with the backup folder, and the hour of the night to make them:

    ```bash
    techwright web --backup-dir /mnt/nas/techwright-backups --backup-hour 2
    ```

1. Make one now, to check it works: `techwright web backup`.
1. To restore a project, clone its bundle into the workspace:

    ```bash
    git clone /mnt/nas/techwright-backups/notes/2026-12-01.bundle workspace/notes
    ```

1. To restore the accounts, stop the server and copy the accounts file back to `.techwright/hub.sqlite` in the
   workspace.

## Check it worked

The backup folder has a bundle for each project with no remote, and a copy of the accounts file, by date. The last
14 of each are kept. A project with a remote is not bundled: its remote is its backup.
