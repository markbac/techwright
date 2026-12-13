# techwright web on your own Docker server

`techwright web` is techwright in the browser, for a server on your own network:

- **Explorer.** Every folder of the workspace is a project. Drag files and whole folders from your computer onto a project or folder to upload them. Drop a folder on the empty space to make it a new project. Drag files inside the explorer to move them. Right-click anything for what you can do with it: new file or folder, upload, download (a folder as a zip), rename, delete.
- **Editor.** Markdown, YAML, PlantUML and the rest, with tabs, autosave, Ctrl+S, folding, snippets and find. It is CodeMirror 6, built into the package, so the page needs nothing from the internet. Fenced code is coloured by its language: Python, shell, YAML, JSON, SQL, C and the like, and techwright's diagram fences (Mermaid, PlantUML, Graphviz and its family, poster blocks, BPMN text) as the VS Code extension colours them. techwright's own syntax is highlighted as in the VS Code extension: directives such as `[[LANDSCAPE]]` and `[[INCLUDE: a.md]]` (hover one to see what it does; one techwright does not know gets a wavy underline), `[[IF:]]` conditions, `{{variables}}`, callouts, `:::` divs, attributes and `[[LISTTABLE]]` cells.
- **Live preview.** A Markdown file as a document, slides or a poster, built again a moment after every save, with every diagram drawn. A build that fails keeps the last good page and shows why.
- **Convert.** One file to Word, PowerPoint, PDF, an HTML page, an HTML deck or a poster, written to the project's `out` folder.
- **Build.** A project with a `techwright.yml` builds as a whole (`techwright build`), or one format of it, with lint first or the site after.
- **Lint.** A file, a folder or a project, with every issue listed. Click one to go to its line.
- **People.** Accounts (local, or GitHub through the server's GitHub App), roles in each project and in its folders, personal spaces, and notifications in the page or on your phone through ntfy.
- **Phones.** On a narrow screen, one part at a time: files, the editor or the preview.

It runs the same commands as the command line. Each tool still runs in a fresh container of the tool image, with no network.

## What the server needs

- Linux with Docker Engine and Docker Compose v2 (`docker compose version`)
- About 4 GB of free memory and 15 GB of disk for the tool image (and 5 to 30 minutes to build it the first time)
- This repository cloned on it

## Install

```bash
git clone https://github.com/markbac/techwright.git
cd techwright/deploy/web
./deploy.sh            # the first run writes .env and stops
nano .env              # check TECHWRIGHT_DATA, set TECHWRIGHT_WEB_PASSWORD (the first admin's)
./deploy.sh            # builds both images, checks them, starts the service
```

Then open `http://<server>:8888/`. Sign in as `admin` with the password from `.env`, change it under **Account**, and add an account for each person under **Users**. People can also sign in with GitHub: see the techwright web chapter of the user guide (`docs/user/reference/web.md`), which also covers roles and notifications.

An existing server keeps working: its old shared password becomes the password of `admin` on the first start of this version.

To update later, run `./update.sh`. It pulls, rebuilds the web image, rebuilds the tool image only if it changed, and restarts.

## How it works

```
browser ──► techwright-web container ──(Docker socket)──► docker run techwright-tools … (one per tool, --network none)
                 │                                          │
                 └──── TECHWRIGHT_DATA, same path in both ───────┘
```

- The `techwright-web` container holds the page and techwright itself. It starts tool containers through the host's Docker socket, as techwright does on a PC.
- Tool containers are handed folders by their path, so `TECHWRIGHT_DATA` (the workspace, temporary files and caches) is mounted at the **same path** on the host and in the container. Don't change one without the other.
- It runs as `PUID:PGID`, the owner of `TECHWRIGHT_DATA`, and joins the socket's group (`DOCKER_GID`). Files it writes are yours on the host.
- The workspace is `TECHWRIGHT_DATA/workspace`. You can also copy projects straight into it, or put a Git clone there.

## Behind Nginx Proxy Manager

Add a proxy host such as `techwright.lan`, forwarding to `http://<server>:8888`, and set `TECHWRIGHT_WEB_URL` to its address. People sign in on the page itself.

- Turn on **Websockets Support** in the proxy host. Live editing needs it; without it, files open for one person at a time.

- If the proxy runs on the same server, set `TECHWRIGHT_WEB_BIND=127.0.0.1` so the port isn't reachable any other way.
- Big uploads need a larger body size. In the proxy host's Advanced tab, add `client_max_body_size 512m;`.
- Long builds keep a request open for no more than a second, because the page polls. Nothing else needs changing.

## Security

The server runs techwright on whatever is uploaded, and it can start containers on the host through the Docker socket. Treat it like SSH access to the server:

- Keep it on your own network. For access from outside, use Tailscale or a VPN, not a port forward.
- Give each person an account of their own, with the lowest role that does their work (`TECHWRIGHT_WEB_DEFAULT_ROLE=reader` or `none` for a strict server).
- Tool containers run without network, capabilities or new privileges, as techwright always runs them. The page refuses any path outside the workspace, and HTML previews run in a sandbox of their own.

## Settings (`.env`)

| Setting | Default | What it is |
|---|---|---|
| `TECHWRIGHT_DATA` | `/srv/techwright` | The data folder, at the same path on the host and in the container |
| `PUID`, `PGID` | your ids | The user the server runs as: the owner of `TECHWRIGHT_DATA` |
| `DOCKER_GID` | the socket's group | The group that may use `/var/run/docker.sock` |
| `TECHWRIGHT_WEB_PORT`, `TECHWRIGHT_WEB_BIND` | `8888`, `0.0.0.0` | Where it listens on the host |
| `TECHWRIGHT_WEB_PASSWORD` | empty | With no accounts yet, the password of an admin account named `admin` |
| `TECHWRIGHT_WEB_DEFAULT_ROLE` | `author` | A signed-in user's role in a shared space that gives them none: `none`, `reader` or `author` |
| `TECHWRIGHT_WEB_URL` | empty | The page's address, for GitHub sign-in and the links in notifications |
| `TECHWRIGHT_WEB_NTFY_URL` | `https://ntfy.sh` | Where notifications go, to each user's own topic |
| `TECHWRIGHT_WEB_GITHUB_CLIENT_ID`, `TECHWRIGHT_WEB_GITHUB_CLIENT_SECRET` | empty | The server's GitHub App, for signing in with GitHub and pushing as each person |
| `TECHWRIGHT_WEB_BACKUP_DIR` | `TECHWRIGHT_DATA/backups` | Where the nightly backups go: best another disk or a NAS |
| `TECHWRIGHT_WEB_BACKUP_HOUR` | `2` | The hour of the night they are made |
| `TECHWRIGHT_WEB_WORKERS` | `1` | Jobs that run at the same time |
| `TECHWRIGHT_WEB_TIMEOUT` | `1800` | Seconds a job may take before it is stopped |

## Git and backups

Every project is a Git repository: a clone of a remote, or one the server makes for a folder that is not one. Edits are committed about two minutes after the last one, and pushed. The page's **Clone a project** takes an `https://`, `ssh://` or `git@` address.

- **GitHub** remotes are reached as the person signed in, with their GitHub token.
- **Other remotes**, and people with local accounts, use the server's own Git credentials: an SSH key in `TECHWRIGHT_DATA/home/.ssh`, or a credential helper set up for the user the server runs as.

Each night the server bundles every project with no remote, and copies its own accounts file, into `TECHWRIGHT_WEB_BACKUP_DIR`, keeping the last 14. To make one now:

```bash
docker compose run --rm techwright-web techwright web backup
```

To restore a project, clone its bundle into the workspace. To restore the accounts, stop the server and copy the file back:

```bash
git clone /srv/backups/notes/2026-12-01.bundle "$TECHWRIGHT_DATA/workspace/notes"
cp /srv/backups/hub/2026-12-01.sqlite "$TECHWRIGHT_DATA/workspace/.techwright/hub.sqlite"
```

## Without Docker for the web part

On any machine where techwright already works, including a Windows PC with WSL:

```bash
pip install -e ".[web]"
techwright web --root ~/techwright-workspace          # http://127.0.0.1:8888, this computer only
```
