---
title: "Share a server and give roles"
type: how-to
topic: web
status: Draft
owner: markbac
review_due: 2027-06-30
---

# Share a server and give roles

Turn a server that only you use into one for a team, with an account for each person and a role in each space.

## Before you start

- `techwright web` running, in single-user mode (see [Your first space](../tutorials/first-space.md)).
- For sign-in with GitHub, a GitHub App registered for the server (see [Signing in with GitHub](../reference/web.md#signing-in-with-github)).

## Steps

1. Add your own account, which becomes the first admin:

    ```bash
    techwright web user add alice --name "Alice Smith" --email alice@example.com --admin
    ```

1. Add an account for each other person: `techwright web user add bob` asks for a password, and
   `techwright web user add bob-gh --github` adds a GitHub user with none.
1. Restart the server listening on the network: `techwright web --host 0.0.0.0`. Keep it on your own network or a
   VPN.
1. Give roles in `techwright.yml`, for each space:

    ```yaml
    spaces:
      procedures:
        path: procedures
        roles: {approver: [alice], reviewer: [carol], author: [bob]}
    ```

    Or give them on the page: a project's menu, **Roles**.

1. To let people see only the spaces they have a role in, start the server with `--default-role none`.

## Check it worked

Sign in as one of the others in a private window. They see the spaces their roles allow, and the **Approve…** item
only where they are an approver. [Spaces and roles](../reference/web.md#spaces-and-roles) lists what each role allows.
