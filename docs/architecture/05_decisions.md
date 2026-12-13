---
title: Architecture decisions
---

# Architecture decisions

Each decision records the context, the choice and its consequences.

## AD-01 Pandoc is the only renderer

- **Context**: techwright began with three tools that drew Word and PowerPoint files themselves, each with its own Markdown parser and gaps.
- **Decision**: pandoc writes every format. techwright prepares its input with Lua filters and finishes Word and PowerPoint files afterwards.
- **Consequences**: one parser for every output, mature format support, and pandoc's own warnings. Docker is needed for every conversion, and pandoc's behaviour can change between versions, so its version is pinned in `tools.lock`.

## AD-02 Every tool runs in one container image

- **Context**: the toolchain is large (TeX, Java, Chromium, Node, Python tools) and differs between machines.
- **Decision**: one image built from a definition in the package, tagged by its hash, run as the calling user with only the folders each step needs.
- **Consequences**: the same results on every machine and in CI, and nothing to install but Python and Docker. The first build takes 5 to 30 minutes and about 4 GB. On Windows it needs WSL 2.

## AD-03 Docker Engine in WSL, not Docker Desktop

- **Context**: Docker Desktop needs a licence in larger companies and adds a layer that changes file paths and permissions.
- **Decision**: on Windows, Docker Engine runs in an Ubuntu or Debian WSL 2 distribution, installed by `techwright setup`.
- **Consequences**: no licence question and Linux file semantics. techwright must translate paths and keep the distro running while a long-lived container needs it.

## AD-04 structurizr-cli reads the DSL, Structurizr Local draws the views

- **Context**: the Structurizr DSL is large and evolving, and diagrams should look as they do in Structurizr.
- **Decision**: structurizr-cli exports the DSL to JSON, which techwright reads. Structurizr Local (successor of the retired Structurizr Lite) draws the views in headless Chromium.
- **Consequences**: no DSL parser to maintain, and identical pictures. Drawing needs Docker and takes seconds to start Local.

## AD-05 Layouts live in `workspace.json` beside the DSL

- **Context**: authors arrange C4 views by hand in Structurizr, and the arrangement must survive edits to the model and reach the documents.
- **Decision**: `techwright c4 up` gives Local the project folder, so it saves layouts to `workspace.json` beside the `.dsl`, and builds take that file with the DSL. The DSL cannot hold manual positions.
- **Consequences**: two files describe one workspace, and both belong in Git. Builds work on a copy, so they never write either file.

## AD-06 Sites are orchestrated, not replaced

- **Context**: teams already use MkDocs or Starlight, with their own themes and plugins.
- **Decision**: techwright writes pages and a navigation file of its own, and runs the site's tool. It never edits the site's configuration, and an engine adapter holds everything engine-specific.
- **Consequences**: an existing site keeps its look, and adding an engine is one class. The site's configuration must take in techwright's navigation file, and `techwright site generate` says so when it does not.

## AD-07 The linter has its own Markdown parser

- **Context**: lint findings need exact lines and source text, and must skip code, links and front matter reliably.
- **Decision**: the linter parses with markdown-it-py into techwright's own document model.
- **Consequences**: precise, fast checks without the container. Two parsers can disagree on edge cases, so the anchor rules are tested against pandoc's own identifiers.

## AD-08 Previews are served, not written beside the outputs

- **Context**: authors want to see a document while they write it. Word and PowerPoint have no live view, and a document open in Word cannot be written. The in-editor Markdown preview cannot draw most diagrams.
- **Decision**: `--watch` builds an HTML twin of each document with the same pipeline, and keeps it in `.techwright/preview`. It serves the twin with a reload script, added as the page is served. Since extension 2.0, the VS Code extension runs that command, and has no preview of its own. Its old instant preview re-implemented techwright's blocks in JavaScript, and drifted from the build.
- **Consequences**: the preview shows every diagram exactly as the build draws it, and a document open in Word does not stop it. It is one HTML page: slides are boxes and page breaks are lines, but Word's page layout is not shown. A first build waits for the tool container.

## AD-09 A poster block is drawn once, and is a picture everywhere else

- **Context**: posters have many native blocks (charts, scales, shapes, protocol and physics diagrams), and authors want the same blocks in Word, PowerPoint, PDF and sites. Writing each block again for each output would double the work and drift.
- **Decision**: a block is drawn by one function, which returns its HTML, or its picture alone when it is all SVG. Documents, decks and sites draw it as a picture through the diagram pipeline: the SVG as it is, or the HTML photographed by the container's Chromium. The VS Code preview shows techwright's own `--watch` page, and draws no block itself.
- **Consequences**: a new block works in every output and in the editor as soon as it is written. In Word and PowerPoint a block made of HTML is a PNG, not editable text. Drawing it needs the tool container.

## AD-10 Specialist fences have a written form, and the heavy libraries an image of their own

- **Context**: circuits, chessboards, molecules, Smith charts and the like are drawn well by existing libraries, which take code. Running code from a document would make every fence a program; the scientific libraries add a few hundred MB that most projects never use.
- **Decision**: each such fence has a short written form, which techwright turns into the JSON of a runner script in the image. No code of a fence runs. The libraries without matplotlib (schemdraw, python-chess, abcjs) are in the tool image. The scientific ones are in a second image, built on top of the tool image the first time a fence needs it.
- **Consequences**: a fence can only say what its written form allows, so a new feature of a library needs a change to techwright. A first use of a scientific fence waits a few minutes for the science image. A project without one stays as small as before.

## AD-11 An HTML deck is drawn by the poster engine, not by pandoc

- **Context**: a deck for a screen, the web or a PDF handout needs no PowerPoint. Marp would add a second slide syntax, and pandoc's HTML slides cannot show poster blocks as they are.
- **Decision**: `deck.py` splits the deck's Markdown into slides as pandoc's PowerPoint writer does. It draws each slide with the poster engine, in a poster theme, with its own script for navigation and the presenter view. Chromium prints its PDF.
- **Consequences**: one Markdown file makes an editable PowerPoint deck and an HTML deck that match. Blocks stay sharp HTML on a slide, and the deck is one file. A slide that overflows is shown and named, not shrunk.

## AD-12 Icon packs are downloaded once and checked, not kept in the repository

- **Context**: poster blocks and Mermaid diagrams need the same icons. The packs are several MB each, and their licences differ.
- **Decision**: the tool image installs the Iconify packs pinned in `package.json`. The host downloads the same versions from the npm registry on first use, checks each against a SHA-256 in `icons.py`, and caches it.
- **Consequences**: an icon looks the same in a block and a diagram, and a poster without icons downloads nothing. An offline machine needs the cache copied across. The build report lists the icons each poster uses, with their licences.

## AD-13 People are in the server's own SQLite file, roles come from the file and the server

- **Context**: approval, history and live editing need named people, and one shared password names no one. Pages must stay plain files in Git.
- **Decision**: `techwright web` keeps accounts, sessions, granted roles and notifications in `.techwright/hub.sqlite` in the workspace, with the standard library's SQLite and scrypt. A space's roles come from its `techwright.yml` and from what an admin grants on the server, and the higher one counts. With no accounts, the server is in single-user mode, on this computer only. GitHub sign-in uses a GitHub App's web flow, so the App can later act as the person for pushes.
- **Consequences**: no new dependency and no database server. Roles can travel with a repository, or be changed at once without a commit. A server on a home network still signs people in with GitHub, as the browser makes the round trip. Moving a server means moving its workspace, which holds the file.

## AD-14 The editor is CodeMirror 6, bundled into the package

- **Context**: the editor was CodeMirror 5 from a CDN, so it needed the internet, and live editing with Yjs needs CodeMirror 6. Building the wiki on CodeMirror 5 would mean building it twice.
- **Decision**: `editors/web` holds the editor's sources and an esbuild script that bundles CodeMirror 6 and them into `src/techwright/web/static/editor.js`. The highlighting rules of the diagram fences are generated from the VS Code extension's grammars, and the folding and snippets are the extension's own code and files. CI checks that the bundle is what the sources build.
- **Consequences**: `pip install` needs no Node, and the page works offline. The bundle is about 800 KB, and a change to the editor or to the extension's folding or snippets needs `npm run build`.

## AD-15 A change is a Git worktree, and edits are committed when they go quiet

- **Context**: several people edit a space at once, changes need branches for review, and a project folder is one working tree. Committing every save would make history unreadable; committing only by hand would lose work.
- **Decision**: a change is a branch `docs/<space>/<change>` checked out in a worktree under `.techwright/changes`, addressed on the page as `project~change`. The server records who saved which file. It commits a worktree's edited files, and only those, about two minutes after the last edit, with the person who edited most as author. It pushes to GitHub with that person's token, kept from their sign-in. It fetches every minute and merges without rewriting history, leaving a clash undone and telling the editors.
- **Consequences**: several changes can be open at once without disturbing the main branch, and commits are few and readable. Code beside the docs is never committed by the page. The tokens sit in the server's accounts file, so that file and its backups need protecting. A clash needs Git by hand, until live editing merges by section.

## AD-16 Live editing shares one Yjs document per open file, and the file stays the store

- **Context**: several people must edit the same page at once (decision 5 of the hub), and pages must stay plain files in Git.
- **Decision**: each open file is a room of pycrdt-websocket, made from the file's text; browsers sync with Yjs, y-websocket and y-codemirror.next. The server checks the room's text every half second. It writes the text to the file a moment after it stops changing, recording which editors sent edits so the commit names them. A change to the file from elsewhere is merged into the document as a minimal edit. A reader's connection drops their edits. Nothing of a room is kept once its last editor leaves: the file is the only store.
- **Consequences**: no database, and Git, builds and previews read ordinary files. A server restart loses at most the last moment of typing, which is written on a clean stop. A change from elsewhere while people are typing waits until the room is quiet. The web server needs WebSockets through any proxy in front of it.

## AD-17 Wiki links name pages, and the index is a cache beside the files

- **Context**: a wiki needs links that read naturally and survive moves, search by section, and backlinks. It also needs to keep plain files in Git as the only record, and the same links in every output.
- **Decision**: `[[...]]` is a link unless it is one of the fourteen directives in capitals. A link names a page by file name or title within its space, or by path when names clash. `wiki.py` resolves links the same way for documents, sites, lint and the web page. The web page's index is `.techwright/index.sqlite`, a file of its own beside the accounts. It holds pages, sections (SQLite FTS5, split by the same parser as `techwright diff`), links, tags and tasks, and is updated on save and every half minute. Backlinks are resolved when asked for, from the links stored by name, so a page added or renamed later is found.
- **Consequences**: links read like prose, and renaming a page updates only the links that would break. The index can be deleted and rebuilt without loss, and is never backed up. A link by title follows the title, so editing a first heading can change what links find; lint reports the links that break.

## AD-18 A blueprint is a folder of plain files that configures what techwright already does

- **Context**: spaces need a structure (page types, templates, required front matter and headings, a view of what is missing), and teams want to write their own. Shipped blueprints may be based on other people's work under other licences, such as Diátaxis under CC BY-SA 4.0.
- **Decision**: a blueprint is a folder with `blueprint.yml`, templates and a skeleton, named by `blueprint:` in `techwright.yml`. It runs no code. Its schema and headings become structure rules of two new types (`front-matter` and `required-headings`), limited to its space's folder. Its coverage view becomes a `coverage` generator, and its types drive `init --blueprint` and "New page of type" in the web editor. Each shipped blueprint folder has its own `LICENSE`. A template's guidance and attribution are in a leading HTML comment that is not copied into new pages.
- **Consequences**: a blueprint is checked like the rest of the configuration and can be written without Python. The same rules work under `lint.structure` without a blueprint. The Diátaxis files stay under CC BY-SA 4.0 beside techwright's MIT code, and pages made from them carry none of their text but headings and front matter. Checks that need more than fields and headings (numbered steps in a how-to, prose in reference) wait for phase 4.

## AD-19 Structurizr Local is reached only through the server, and the DSL is read for lines but never parsed for meaning

- **Context**: authors arrange C4 views in Structurizr Local, which hard-codes its addresses at the root (`/static`, `/workspace/1`, `/api`) and has no sign-in of its own. A hub server must not publish a port per workspace or let a page that is not its own act with a user's sign-in. Editor findings, links and the model diff need lines and identifiers, which the JSON export does not carry.
- **Decision**: the server starts one Local per workspace. In a container it reaches Local on its own engine network, by container name; otherwise Local takes a free port of 127.0.0.1. The server passes requests on under `/c4/<key>/`, moving Local's root addresses under that prefix. The key is a random token given to whoever starts or joins the session, and it alone lets a request through. Local's pages are served with a CSP `sandbox` (an opaque origin, no cookies sent, in-memory stand-ins for its storage), so they never act as the site. A saved `workspace.json` is noticed by its modification time and committed as the arranging user's edit. Meaning still comes only from `structurizr-cli` ([AD-04](#ad-04-structurizr-cli-reads-the-dsl-structurizr-local-draws-the-views)). techwright's own reading of the DSL (`c4/dsl.py`) only finds where elements and relationships are defined and which files are included. That is enough to place findings, resolve `[[c4:…]]` and match elements across versions by identifier.
- **Consequences**: no port, no extra host and no change to sign-in for arranging, and one Local serves everyone arranging a workspace. The address rewriting depends on how Local writes its pages, so a new Local version is checked before its digest is locked. A DSL construct the line reader does not know places its findings at line 1 rather than failing. Reading an old version for the diff runs the CLI on a copy from `git archive`, cached by commit.

## AD-20 Queries are a small language of their own, and blueprints reach further only through generators and rules

- **Context**: phase 4 asked for lists of pages by their front matter and checks of what a kind of page is like. It also asked for arc42 chapters that hold views of the C4 model, requirements traced to tests, and Johnny.Decimal IDs. Each could have been code in a blueprint, but blueprints run no code ([AD-18](#ad-18-a-blueprint-is-a-folder-of-plain-files-that-configures-what-techwright-already-does)). And a query language that ran expressions would run whatever a page held.
- **Decision**: `query.py` parses a ```` ```query ```` fence into a fixed shape (source, folder, condition, order, limit, columns) and evaluates it over front matter. It runs no code and reads only the space it is in. It is expanded with the directives, so the preview, documents and sites show the same table. Blueprints gained `views.generators` (the existing generators, with `{space}`), two rule types (`content` and `unique`) and one setting, `numbering: johnny-decimal`. Johnny.Decimal IDs are given at the time the page is made and recorded in `doc-numbers.yml` under `ids`, apart from document numbers. The `c4` generator writes chosen levels of the model as one page without front matter, for a chapter to include.
- **Consequences**: arc42, requirements and Johnny.Decimal are plain-file blueprints like Diátaxis and PARA, and their checks work without a blueprint under `lint.structure`. A query cannot reach other spaces or compute values: what it cannot say needs a generator. Diátaxis checks are heuristics, warnings to read, not proof. Two people giving out an ID at once meet as a merge conflict in the register, as document numbers do. The arc42 blueprint is CC BY-SA 4.0 like Diátaxis; pages made from it carry its chapter titles but none of its guidance text.

## AD-21 Document control is a level per folder, enforced by lint and the register

- **Context**: phase 5 adds document control to spaces that need it, and not to personal notes. Before it, `status` and `version` were free text, the front matter and the code used two names for the document number, and `doc-numbers.yml` only gave numbers out. The server can see every project of its workspace, but each repository's register sees only its own.
- **Decision**: `control:` sets a level (`none`, `light`, `controlled`) for a folder, as `blueprint:` does, and the deepest folder wins. The checks are three lint rules (`DOC015` to `DOC017`) in `control.py`, not structure rules, because they read dates against today and numbers against the register. The control fields stay in the front matter's `extra`, so outputs get them as before. `document_number` is the one name, with the old spellings read as aliases. The register check matches numbers. It does not need the register to name the file, because legacy entries name a build file. The server reads every project daily for review dates and numbers in two projects, and tells people through the existing notifications.
- **Consequences**: a space opts in with one line, and CI enforces it with `techwright lint --strict` and `techwright register`. A page opts out with `control: none`. An owner is matched to a user by login, name or email, so an owner who is not a user gets no reminder (the server logs how many). Review, approval and releases build on these fields ([AD-22](#ad-22-a-release-is-a-git-tag-and-everything-else-is-read-back-from-the-tags)).

## AD-22 A release is a Git tag, and everything else is read back from the tags

- **Context**: a controlled document needs a version, a record of who approved it, a revision history, frozen files and a library. These could be kept in the server's database, in front matter, or in Git. A document may live in a docs repository or beside code, on GitHub or not. GitHub never lets a pull request's author approve it.
- **Decision**: Approve tags the approving commit `<document_number>/v<MAJOR.MINOR.PATCH>` with an annotated tag. Its trailers record the approver, the page, the code version and the level. The revision history, `techwright releases` and the library read the tags; nothing else keeps a list. The level is suggested from `techwright diff`'s section changes, and the approver confirms it. A change is merged by Approve: on GitHub through its pull request, recorded as a comment there, else on the server. Review comments live where the review is: a pull request's threads, or a review file in the branch, anchored to sections and quotes. Frozen files are built once from the tag, with checksums, and published as a GitHub Release or committed. In a source repository, Approve merges only pull requests that touch only docs, as the GitHub App, which the ruleset lets bypass required reviews.
- **Consequences**: the history survives without the server; a clone has it all, and CI can build the revision history from tags (with `fetch-depth: 0`). A tag pushed by hand counts as a release, so tag pushes should be limited to the server or maintainers. Front matter `version` and `status` follow the tags but are not the record. The wording-only threshold is a heuristic. On GitHub, branch protection must not require reviews, except where the App is a bypass actor. Frozen files committed to a repository add to its size; large ones belong in Git Large File Storage.

## AD-23 Docs repositories call techwright's workflows, and pull its images by hash

- **Context**: every docs repository needs the same checks, site, releases and review reminders. Copying the workflows into each would leave them to drift. The tool image takes up to half an hour to build, which a CI run should not pay. The server is not reachable from GitHub, so it polls.
- **Decision**: techwright ships reusable workflows. Its command `init --workflows` writes short callers for them, pinned to the moving major tag v0. What the workflows need to know comes from `techwright ci`, so their YAML stays short and tested. The project's CI publishes the images to the GitHub Container Registry, tagged by the hash of their definition. The runtime pulls the image with the hash it needs. It builds the image only when the registry does not have it. A relay may forward GitHub's push webhook to the server, checked by its secret.
- **Consequences**: a fix to a workflow reaches every docs repository at the next release, and a repository that wants control pins a full version and lets Dependabot move it. CI runs pull an image rather than build it. The images are public. Gitea and Forgejo run the workflows without code scanning, the comment or Pages, and that has not been tested. Polling stays the fallback, at ten minutes when a webhook is set.
