---
title: "techwright web"
type: reference
topic: web
status: Draft
owner: markbac
review_due: 2027-06-30
---

# techwright web

`techwright web` is techwright in the browser. It serves a workspace folder: every folder in it is a project, with an explorer, an editor, a live preview, and jobs that convert, build and lint. This chapter covers who may use it and what they may do there, the editor, and signing in with GitHub. To run it on a server of your own with Docker, see `deploy/web/README.md` in the repository.

```bash
pip install -e ".[web]"
techwright web                    # ./workspace on http://127.0.0.1:8888, for you alone
```

`scripts/update.ps1` installs the web packages too. If any are missing when `techwright web` starts, it installs them. In a virtual environment, such as the `.venv` that `update.ps1` makes, it goes ahead. In a shared Python it asks first. When it cannot ask, it prints the `pip` command to run.

> **Important:** The server runs techwright on whatever is uploaded, and builds start containers. Keep it on your own network, or reach it through a virtual private network (VPN) such as Tailscale. Never forward a port to it from the internet.

## Starting and stopping

`techwright web` runs until you stop it, in any of these ways:

- **Ctrl+C** in its terminal.
- **Quit** in the page's account menu, the button with your name. In single-user mode it is yours; with accounts, only an admin has it.
- **`techwright web stop --root FOLDER`** from another terminal, for the server of that workspace.

Live edits are saved, and waiting commits are made, before it stops. A server still stopping after 15 seconds ends at once.

To keep it running without a terminal open, start it in the background:

```bash
techwright web --root C:\Work\Docs --background   # prints the address, then returns
techwright web stop --root C:\Work\Docs           # stops it
```

What it prints goes to `.techwright/web/server.log` in the workspace. A running server writes its port and a stop token to `.techwright/web/server.json` there, which `techwright web stop` reads.

## Single-user mode

With no accounts, the server is in single-user mode. Everyone who reaches the page is you, named by `git config user.name` and `user.email`, and may do everything. That suits a PC, so in this mode the server only listens on this computer (`127.0.0.1`). It refuses another address until there is an account.

To share the server, add an account. The first account is an admin. From the page, choose your name at the top right, then **Add an account, to share this server**. From the command line:

```bash
techwright web user add alice --name "Alice Smith" --email alice@example.com --admin
techwright web --host 0.0.0.0
```

Once there is an account, every request needs one. The page asks people to sign in with a name and password, or with GitHub when the server has a GitHub App (see [Signing in with GitHub](#signing-in-with-github)).

> **Note:** The shared password of earlier versions (`TECHWRIGHT_WEB_PASSWORD`) is gone. If it is set when the server has no accounts, the server makes an admin account named `admin` with that password, so an existing server keeps working. Sign in as `admin`, change its password, and add an account for each person.

## Accounts

There are two kinds of account:

- **Local accounts** have a name and a password, hashed with scrypt. Use them for people without GitHub, or for a server with no internet access.
- **GitHub accounts** sign in with GitHub. An admin adds them by their GitHub user name, with no password. The first time they sign in, the account takes their name from GitHub and their GitHub noreply email (`12345+login@users.noreply.github.com`).

Everyone can change their own password and their ntfy topic under **Account**. Admins manage accounts under **Users**, or from the command line:

| Command | What it does |
|---|---|
| `techwright web user add NAME [--admin]` | Adds a local account, and asks for its password |
| `techwright web user add NAME --github` | Adds an account for the GitHub user `NAME` |
| `techwright web user list` | Lists the accounts |
| `techwright web user password NAME` | Sets an account's password |
| `techwright web user remove NAME` | Removes an account, with its roles and notifications |

The accounts, sessions, roles and notifications are kept in `.techwright/hub.sqlite` in the workspace. Pages stay plain files.

## Spaces and roles

A space is where roles apply. Every project is a space, named as its folder. A project's `techwright.yml` can also make folders of it spaces of their own, with roles. One whose `path` is `.` gives the project's own roles:

```yaml
spaces:
  all:
    path: .
    roles: {admin: [alice]}
  design:
    path: design
    roles: {approver: [alice], author: [bob, carol]}
  user:
    path: userdocs
    roles: {author: [dave]}
```

The names in `roles` are account names: local names, or GitHub user names. A file in `design/` is in the space `project:design`; any other file is in the project's own space.

The roles, lowest first, are `reader`, `author`, `reviewer`, `approver` and `admin`. Each allows what the ones before it allow:

| Role | What it allows |
|---|---|
| `reader` | See the space's files, preview them, lint and check them |
| `author` | Change, upload, move and delete files, convert and build |
| `reviewer` | As `author`, and comment on and resolve the comments of a review |
| `approver` | As `reviewer`, and approve a controlled document (see [Document control](document-control.md)) |
| `admin` | Give roles in the space, and delete the whole project |

Someone's role in a space is the highest of these:

- the role `techwright.yml` gives them;
- the role an admin of the space gives them on the page (a project's menu, **Roles**);
- the server's default role, for a space that is not personal: `author` unless the server is started with `--default-role reader` or `--default-role none`.

An admin of the server is an admin of every space. Whoever makes a project is an admin of it.

With `--default-role none`, people see only the spaces they have a role in. A project where they can see only some folders shows only those folders.

### Personal spaces

A project folder named `@` and an account name, such as `@alice`, is that person's personal space. Only they see it, unless they give someone a role in it. Make yours with **New project** and the name `@` followed by your account name.

### Spaces on GitHub

Roles are per space, but GitHub's permissions are per repository. When someone signs in with GitHub, the server checks each space they may change (`author` or higher) whose folder is a clone of a GitHub repository. Where they cannot push to that repository through the server's GitHub App, they and the admins get a notification. Give them write access to the repository, or install the App on it.

## Notifications

The bell at the top shows notifications: a role given or taken away, a build or other job you started that finished or failed, and the GitHub access warning above. In single-user mode there are none.

Notifications can also reach your phone through [ntfy](https://ntfy.sh). Install the ntfy app, subscribe to a topic of your own that is hard to guess, and enter the same topic under **Account**. The server sends to `https://ntfy.sh` unless it is started with `--ntfy-url` and the address of an ntfy server of your own. With `--url` set to the page's address, a notification opens the page when tapped.

## Finding your way

The page has five parts: the header, the explorer on the left, the editor, the pane on the right and the status bar.

- **The header** shows where you are, as breadcrumbs: the project, its folders and the file. Choose the project for its home page, or a folder to show it in the explorer. **Library** lists the approved versions of controlled documents. **?** opens this guide.
- **Find anything** (Ctrl+K) finds a page by its title or path, and runs a command by its name, such as `preview`, `sync`, `approve` or `convert`.
- **The explorer** lists the projects and their files. Each space has a colour of its own and the name of its blueprint, such as Diátaxis or arc42. A page shows its status, such as Draft, In review or Approved with its version. A project shows its branch, with ⇅ when it has a remote. Right-click anything, or choose its **⋯**, for what you can do with it.
- **The pane on the right** has five groups. **Preview** shows the file as it builds. **Check** has lint, the links to a page and the jobs. **Changes** has the edited files, the history and the review. **Find** has search and tasks, and **Help** is this guide. A count on a group says how many issues or edited files it has. Alt+1 to Alt+5 open the groups.
- **The status bar** shows the branch, whether the file is saved and when the project was last committed, and **Sync**. Sync commits what is waiting, brings in others' changes and sends yours. It shows ↓ for commits to bring in and ↑ for commits to send.

With no file open, the editor shows the project's **home page**. It has the project's spaces with their pages by status, and its recent commits and open changes. It also lists the pages whose review is overdue and the tasks due this week. Choose **Project home** on a project's menu to open it. On a first run, it offers to clone a repository, make a project, add the examples or read this guide.

**Read** in the preview hides the editor, so the preview fills the window as a viewer of the pages (Alt+R). A link in the preview opens the page it names, previewed the same way, at the heading it names. **Edit** shows the editor again.

- **Back** returns to the page read before (Alt+←), even after you reload the page.
- A page opened by a link closes again when you leave it, unless you changed it.
- A link to another site opens in a new tab.

Click a picture or a diagram in a document's or poster's preview to see it over the whole window. Scroll to zoom, drag to move it, and double-click to switch between fitting the window and its actual size. Escape closes it.

The editor has one bar. It holds the writing tools, the preview, **Convert** and **⋯**, which has **Lint**, **Find and replace**, **History** and **Save as I type**. A Markdown page previews as a document until you choose another preview. When the editor is narrow, the writing tools take a row of their own.

The **writing tools** are heading, bold, italic, struck through, code, link, picture, lists, quote, code block, table and a line across. Each works on the words you chose, or puts in an example to type over. A second click takes bold, a list or a quote off again, and Heading steps down a level each click.

Ctrl+B, Ctrl+I and Ctrl+Shift+K are bold, italic and link. From the keyboard, Tab reaches the tools as one stop and the arrow keys move along them.

**Check as I type** checks the page a moment after you stop typing, with techwright's own rules. A dot in the margin and a wavy line mark each issue, and its message shows when you point at it. The count on the toolbar goes to the next issue. Vale's checks run only with **Lint**, as they take longer.

On a phone, the bar at the bottom has **Files**, **Write**, **Read** and **Find**. Write shows how many issues the page has, and Find opens Find anything.

Markdown is written in a proportional font, with headings at their size. Code, front matter and tables stay monospaced. Find anything's **Prose font on or off** turns it off.

Each dialog has **? Help**, which opens the guide's page on what it does. Press **?** outside the editor, or choose **Shortcuts** in the status bar, for the keyboard shortcuts. F1 opens the guide.

The guide is the `docs/user` folder of the techwright the server runs, so it matches its version and needs no network. A server installed without the examples has no guide in the page.

## The editor

The editor is CodeMirror 6, built into the package with techwright's own Markdown, so the page needs nothing from the internet:

- **Highlighting.** Markdown, YAML front matter, and the code in fences by its language. techwright's diagram fences (Mermaid, PlantUML, Graphviz and its family, poster blocks, BPMN text, arch-text) are coloured as the VS Code extension colours them. So are directives such as `[[LANDSCAPE]]`, conditions, `{{variables}}`, callouts, `:::` divs, attributes and the cells of a `[[LISTTABLE]]`.
- **Hovers.** Point at a directive to see what it does. One that techwright does not know, such as a typo, has a wavy underline.
- **Folding.** The arrows beside the line numbers fold headings, fences, `[[IF:]]` to `[[ENDIF]]`, `[[BLOCK:]]` to `[[ENDBLOCK]]`, `[[LANDSCAPE]]` to `[[PORTRAIT]]`, tables and `:::` divs.
- **Snippets.** Start typing a snippet's name, such as `note`, `listtable`, `mermaid` or `if`, and choose it from the list. The snippets are the VS Code extension's. Tab moves to the next place to fill in.
- **Keys.** Ctrl+S saves, Ctrl+F finds and replaces (or **Find and replace** in the editor's **⋯** menu), Ctrl+Z undoes, Tab indents a selection.
- **Source files.** Any file that is not a known binary type opens in the editor, highlighted by its suffix or name. That covers C and C++, Python, Java, C#, Go, Rust, TypeScript, shell, PowerShell, Makefiles, Dockerfiles and many more. A file the server finds is not text after all, because it has a zero byte, is shown as a file to download.
- **PDF and Word.** A `.pdf` opens in the browser's own PDF viewer, with its pages, search, zoom and printing. A `.docx` is drawn in the page, with its headings, tables, pictures, headers and footers. The Word viewer runs in the browser and loads the first time you open a `.docx`, so nothing is converted on the server. It is close to Word's own layout, not the same: download the file to see it exactly.
- **Structurizr DSL.** A `.dsl` file has its own highlighting, folding of `{ … }` blocks and snippets, and a diagrams preview. Lint shows the model checks at their lines, **Arrange views** opens Structurizr Local, and its history has **Model changes**. See [In techwright web](../how-to/c4.md#in-techwright-web).

## The diagrams page

`/diagrams` is a page for diagrams alone. Choose **Diagrams** in the header to open it. It lists the diagram files in the projects you can read, and has a gallery with an example of each type.

To start a diagram, choose its type in the gallery or **New diagram**, then give it a name, a project and a folder. It starts from the example shown.

| Type | File |
|---|---|
| BPMN process | `.bpmnt` |
| Architecture sketch | `.archt` |
| Mermaid | `.mmd` |
| PlantUML | `.puml` |
| Graphviz | `.dot` |
| C4 model (Structurizr) | `.dsl` |
| Timing diagram (WaveDrom) | `.wavedrom.json` |
| Charts (Vega-Lite and Vega) | `.vl.json`, `.vg.json` |
| ASCII drawing (ditaa) | `.ditaa` |
| Byte layout (bytefield-svg) | `.edn` |
| Placed drawing (Pikchr) | `.pikchr` |
| Syntax diagram (railroad) | `.railroad` |

- **The text** is on the left, highlighted for its language. It is saved as you type, and others can edit it with you, as in [live editing](#live-editing).
- **The drawing** is on the right, and is drawn again when you stop typing. Scroll to zoom, drag to move it, and double-click to fit it. **Full window** (F) shows it over the whole window.
- **A mistake** is marked at its line and listed under the drawing. The last good drawing stays, faded, until the text is right again. BPMN and architecture diagrams show the codes of their own checks, such as `BT303`.
- **Help** shows how to write the type that is open, with examples. It is part of techwright, so it works offline.
- **Download PNG** saves the picture. **Other formats** has SVG and the source text. A BPMN process also saves as BPMN 2.0 (`.bpmn`), and an architecture sketch as an Excalidraw scene (`.excalidraw`).

A Structurizr model has several views, so choose one above the drawing. It is drawn from the saved file, a moment after you stop typing.

**Copy view link** copies a link that opens the diagram to view, with no editor. A person who is signed out signs in first, and the link then opens. The link gives no access of its own: they need the reader role or more in the diagram's space. A reader always sees the diagram this way, and an author can choose **Edit**.

## Live editing

Everyone who opens a file they may change edits one shared document. What one types reaches the others as they type, with each person's cursor and name in their colour. The editor's bar says **Live**, and who else is there. There is nothing to save: the server writes the document to its file a moment after the last key. The commit names everyone who typed (see [Saving](#saving)).

- **Undo** (Ctrl+Z) undoes your own typing, not the others'.
- **Readers** see the document change as others type, but cannot change it.
- **A change from elsewhere** reaches the live document as an edit, so everyone sees it at once. This covers a pull from the remote, a restored version and a file changed on the server.
- **Save with message**, closing a change and leaving the page write the live documents first, so a checkpoint has everything typed so far.
- **Every text file** the editor opens is live: Markdown, `techwright.yml`, PlantUML, Structurizr DSL and the rest.

If the live document cannot be reached, the file opens as before, saved by the page, and a message says so.

## The wiki

Pages link to each other with `[[Page name]]`, as [Links between pages](writing.md#links-between-pages) describes. The page adds what a wiki needs around them:

- **Follow a link**: Ctrl+click it (Cmd+click on a Mac). A link to a page that is not there yet offers to make it, in the link's space, with the link's name as its title.
- **Go to a page**: Ctrl+K (or 🔎 above the projects) lists every page you can see; type part of its title or path, and Enter opens it.
- **Search**: the **Search** tab finds every word you type, in the sections of every page you can see. A hit names the section, such as `Install > Windows`, and opens the page at it.
- **Links**: the **Links** tab lists the pages that link to the open one. For a `.dsl`, it lists the elements the file defines, each with the pages that link to it with `[[c4:Identifier]]`; Ctrl+click on such a link opens the definition ([Linking to elements](../how-to/c4.md#linking-to-elements)).
- **Rename a page** from its menu: the links to it that would no longer find it are changed to its new name, keeping their heading and text.
- **Blueprints**: in a space with a [blueprint](blueprints.md), **New page of type…** in a menu makes a page from one of its templates. **Archive** moves a page or folder to its archive, and changes the links that would no longer find it. **Use a blueprint…** on a folder without one gives it a shipped blueprint, such as PARA for your personal space. In a Johnny.Decimal space, make the page from a category folder: it is named and given the category's next ID, and the register is committed with it.
- **Queries**: a ```` ```query ```` fence shows, in the preview, a table of the pages or tasks of the space it asks for, such as `pages where status = draft order by title`. See [Queries](blueprints.md#queries).
- **Tasks**: a line `- [ ] something` is a task, and `due:2027-01-31` in it a date. The **Tasks** tab lists the open tasks of the project of the open file, soonest first, with those overdue in red.
- **Today's page**, in your menu, opens a page for today in your personal space (`@you/daily/2026-12-02.md`), made the first time with a place for notes and tasks.
- **Capture**: **Capture to my inbox**, in your menu, adds a note to the end of `@you/inbox.md`, as a task to sort out later. On a phone, open `/capture` and add it to your home screen, with the browser's **Add to Home Screen** or **Install app**. It then opens as an app of its own, with just the note box.

The wiki's index of pages, sections, links and tasks is `.techwright/index.sqlite` in the workspace. A page saved on the page is indexed at once, and a page changed another way (a pull, a copy) within half a minute. The index is only a cache, so it is safe to delete. `techwright hub index` brings it up to date from the command line, and `techwright hub index --rebuild` makes it again.

## Git: saving, changes and history

Every project is a Git repository. A project cloned from a remote is one already. For a folder that is not, the server makes one when a file is first saved, with the project's files as they were in the first commit. It leaves outputs (`build/`, `out/`) out. A project inside another repository, such as a workspace kept in Git, has no history of its own on the page.

### Saving

A file you cannot change live is saved by the page as you type. About two minutes after the last edit in a project, or when you leave the page, the files edited there are committed. Only those files are committed, so code and anything changed by other means are left alone. The person who edited most is the commit's author, and the others are named with `Co-authored-by:`. Each commit is then pushed. History is never rewritten.

To mark a point in the history, choose **Save with message** on the project's menu or in the **Changes** tab. It commits everything changed so far, with your message, as a checkpoint.

### Changes

A change is a branch of its own, `docs/<space>/<change>`, for work that should be reviewed before it reaches the main branch. Choose **Start a change** on a project's menu, or in the **Changes** tab, and give it a name, such as `pump limits`.

The change shows under the project, and everyone who opens it edits the same files: the project's main branch is left as it is. Close a change from its menu when it is done. Its commits stay on its branch, to merge with a pull request.

Several changes can be open at once. Each is a Git worktree of its own, kept in `.techwright/changes` in the workspace.

### Remotes

The server pushes every commit and fetches each remote about once a minute. A project with no edits waiting is brought up to date: fast-forwarded, or merged when both sides changed. A merge that clashes is left undone, and the people who edited there are told, to merge with Git.

- **GitHub** is reached as the person who made the commit, with the token from their GitHub sign-in, renewed when it expires.
- **Other remotes**, and people with local accounts, use the server's own Git credentials: an SSH key, or a credential helper set up for the user the server runs as.

To add a project from a remote, choose **⤓** (Clone a project) above the projects and give its address. For a large code repository, tick the box to check out only the folders its `techwright.yml` names under `spaces:`, and the files at its top.

### History

**History**, in the editor's **⋯** menu or a file's menu, lists the file's versions, newest first. Each version shows its author, its message and, for Markdown, the sections it added, removed or changed. **View** shows a version, and **Restore** puts it back as a new edit, so nothing in the history is lost.

### Pasted and dropped files

Paste or drop a file into the editor to keep it in an `assets` folder beside the page, under a name not yet taken. A link to it goes in where the cursor is, as a picture for an image. A file over 5 MB is committed through Git LFS when Git LFS is installed.

### Backups

A project with a remote is backed up by its remote. Each night, at 02:00 or the hour of `--backup-hour`, the server makes a `git bundle` of every project with no remote. It also copies its own accounts file, into the backup folder: `--backup-dir`, by default `.techwright/backups` in the workspace. Use another disk or a NAS. The last 14 of each are kept. `techwright web backup` makes one now.

To restore a project, clone its bundle into the workspace. To restore the accounts, stop the server and copy the copy back:

```bash
git clone backups/notes/2026-12-01.bundle workspace/notes
cp backups/hub/2026-12-01.sqlite workspace/.techwright/hub.sqlite
```

## Phones and tablets

On a narrow screen, the page shows one part at a time. Choose **Files**, **Editor** or **Preview** in the bar at the bottom. Opening a file goes to the editor. Each file and folder has a **⋯** button for what a right-click shows on a computer. Reading, finding and small edits work well on a phone. Write longer pieces, and build, on a computer.

## Signing in with GitHub

Signing in with GitHub needs a GitHub App, registered once for each server by its admin:

1. On GitHub, open **Settings**, **Developer settings**, **GitHub Apps**, **New GitHub App**. For an organisation, use the organisation's settings instead.
1. Give it a name, such as `techwright on pump.lan`, and a homepage URL (the page's address is fine).
1. Set the **Callback URL** to the page's address followed by `/auth/github/callback`, such as `http://techwright.lan:8888/auth/github/callback`. GitHub sends the browser there, so a home-network address works.
1. Leave **Expire user authorization tokens** ticked. Leave **Webhook** unticked, unless a relay forwards it to the server (see [The server without polling](../how-to/github-workflows.md#the-server-without-polling)).
1. Under **Repository permissions**, give **Contents** read and write, **Pull requests** read and write, and **Metadata** read. The server pushes, opens pull requests and makes releases as the person signed in.
1. Create the App. On its page, note the **Client ID** and the **App ID**, and generate a **client secret**. Generate a **private key** too: with it, Approve merges as the App where a ruleset requires reviews.
1. Install the App (**Install App**) on the repositories of your spaces.
1. Start the server with the client ID and secret:

    ```bash
    export TECHWRIGHT_WEB_GITHUB_CLIENT_ID=Iv23li...
    export TECHWRIGHT_WEB_GITHUB_CLIENT_SECRET=...
    techwright web --host 0.0.0.0 --url http://techwright.lan:8888
    ```

1. Add each person with `techwright web user add THEIR_GITHUB_NAME --github`, or under **Users**. They can then sign in with **Sign in with GitHub**.

> **Warning:** Keep the client secret and private key in the server's settings (`.env` for the Docker server), never in a repository.

## Settings

| Option | Setting | Default | What it is |
|---|---|---|---|
| `--root` | `TECHWRIGHT_WEB_ROOT` | `workspace` | The workspace folder |
| `--host`, `--port` | `TECHWRIGHT_WEB_HOST`, `TECHWRIGHT_WEB_PORT` | `127.0.0.1`, `8888` | Where the server listens |
| `--default-role` | `TECHWRIGHT_WEB_DEFAULT_ROLE` | `author` | The role in a shared space that gives someone none: `none`, `reader` or `author` |
| `--url` | `TECHWRIGHT_WEB_URL` | each request's address | The page's address, for GitHub's callback and the links in notifications |
| `--ntfy-url` | `TECHWRIGHT_WEB_NTFY_URL` | `https://ntfy.sh` | The ntfy server notifications go to |
| | `TECHWRIGHT_WEB_GITHUB_CLIENT_ID`, `TECHWRIGHT_WEB_GITHUB_CLIENT_SECRET` | none | The GitHub App, for signing in with GitHub |
| | `TECHWRIGHT_WEB_GITHUB_APP_ID`, `TECHWRIGHT_WEB_GITHUB_PRIVATE_KEY` | none | The App's id and the path of its private key (`.pem`), to merge as the App |
| | `TECHWRIGHT_WEB_GITHUB_WEBHOOK_SECRET` | none | The webhook's secret, for push events through a relay. With it, remotes are polled every ten minutes |
| | `TECHWRIGHT_WEB_PASSWORD` | none | With no accounts yet, the password of an admin account named `admin` |
| `--backup-dir` | `TECHWRIGHT_WEB_BACKUP_DIR` | `.techwright/backups` in the workspace | Where the nightly backups go |
| `--backup-hour` | `TECHWRIGHT_WEB_BACKUP_HOUR` | `2` | The hour of the night they are made, local time |
| `--workers`, `--timeout` | `TECHWRIGHT_WEB_WORKERS`, `TECHWRIGHT_WEB_TIMEOUT` | `1`, `1800` | Jobs that run at once, and the seconds one may take |
