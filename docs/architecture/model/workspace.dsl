workspace "techwright" "The C4 model of techwright, the Markdown technical documentation toolset." {

    !identifiers hierarchical

    model {
        author = person "Author" "Writes technical documentation in Markdown and builds it into Word, PowerPoint, PDF, HTML and web sites."
        reader = person "Reader" "Reads the documents and sites that techwright builds."
        approver = person "Approver" "Reviews and approves controlled documents in techwright web."

        ci = softwareSystem "CI pipeline" "Runs the same build and lint commands on every change, such as GitHub Actions." "External"
        registries = softwareSystem "Package registries" "Docker Hub, GitHub releases, PyPI and npm: where the tool image and site builds download their tools." "External"
        github = softwareSystem "GitHub" "Hosts repositories, pull requests, releases and Pages, signs people in, and runs the reusable workflows. Its techwright App acts for the signed-in user." "External"
        remotes = softwareSystem "Git remotes" "Gitea, Forgejo or a bare repository on a server or NAS, reached with the server's own credentials." "External"
        ntfy = softwareSystem "ntfy" "Sends notifications to phones, on a topic each person chooses." "External"
        ghcr = softwareSystem "GitHub Container Registry" "Holds the tool and science images, tagged by the hash of their definition." "External"
        office = softwareSystem "Word and PowerPoint" "Open the built documents and decks, and are where documents start before techwright imports them." "External"

        techwright = softwareSystem "techwright" "Turns Markdown into Word, PowerPoint, PDF, HTML and web sites, checks the writing, and documents C4 models." {
            cli = container "techwright command" "The techwright command and Python package. Reads techwright.yml, prepares the Markdown and starts every tool in the tool image." "Python 3.10+" {
                commands = component "Commands" "Parses the command line and hands each command to its module: build, docx, slides, poster, lint, check, generate, stats, diff, c4, site, import, init, new, template, tools, doctor, setup, migrate. Runs the build pipeline around the documents." "argparse"
                configuration = component "Configuration" "Loads techwright.yml and checks every key, so a mistake is an error that names its place." "PyYAML"
                pipeline = component "Build pipeline" "Joins a document's sources, expands includes, conditions and variables, and picks the template and the output name." "Python"
                diagrams = component "Diagram renderer" "Turns diagram fences, poster blocks, plots and the written forms of specialist fences into pictures with the right tool, and keeps them in a cache." "Python"
                posters = component "Poster builder" "Makes a self-contained HTML poster from Markdown: its layout, themes, fonts, maths and native blocks, drawn as SVG and HTML." "Python, segno, latex2mathml"
                deck = component "HTML deck" "Makes a self-contained HTML deck of a deck's slides, drawn by the poster engine, with navigation, a presenter view and a PDF of one slide a page." "Python, JavaScript"
                icons = component "Icons" "The icon packs of poster blocks: downloaded once, checked and cached, with a project's own icons, credits and a licence list." "Python, Iconify JSON"
                diagramCli = component "Image command" "techwright diagram and render_diagram(): draw one diagram, poster block or plot as an SVG, PNG, WebP or PDF file, or every one of a Markdown file." "Python"
                pandocEngine = component "Pandoc engine" "Runs pandoc with techwright's Lua filters, then finishes Word and PowerPoint files: templates, placeholders, captions, footers." "pandoc, Lua, python-docx, python-pptx"
                c4 = component "C4 integration" "Reads Structurizr workspaces, writes chapters from the model, draws the views and runs the live editor." "structurizr-cli, Structurizr Local"
                linter = component "Linter" "Checks the writing with the built-in rules, structure rules, markdownlint and Vale, and reports one list." "markdown-it-py, Vale"
                importers = component "Importers" "Turn Word documents and PowerPoint decks into Markdown that builds again." "python-docx, python-pptx"
                site = component "Site generator" "Writes a page per source file and the navigation for MkDocs or Astro + Starlight, then builds the site." "pandoc, MkDocs, Astro"
                scaffold = component "Project scaffold" "Starts a new project: techwright.yml, a first document, a C4 model, templates and a site." "Python"
                runner = component "Tool runner" "Starts a program in a fresh container as the calling user, with only the folders it needs, and reports its whole output when it fails." "Docker CLI, WSL"
                generators = component "Content generators" "Write Markdown from other sources before the build: glossaries, indexes, traceability, API references, diagram files, commands." "Python, entry points"
                analysis = component "Analysis" "Counts what documents hold, checks a project without building it, and compares versions by section." "Python, Git"
                report = component "Build report" "Records the tools, sources, outputs, diagrams and warnings of a build as JSON." "JSON schema"
                watch = component "Live preview" "With --watch, builds documents, decks and posters again on every save, and writes an HTML twin of each. Serves the pages on 127.0.0.1 with a script that reloads them." "Python, the standard HTTP server"
            }
            toolImage = container "Tool image" "Every program that is not Python: pandoc, XeLaTeX, PlantUML, Mermaid, Graphviz, the diagram tools, Chromium, structurizr-cli, Vale, markdownlint, MkDocs and Node." "Docker image on Debian 12"
            scienceImage = container "Science image" "Optional: the tool image with the scientific libraries some fences need, such as RDKit, matplotlib and CoolProp. Built the first time a fence needs it." "Docker image on the tool image"
            vscode = container "VS Code extension" "Starts the live preview (--watch) of the open file with the right command and shows it beside the editor. It draws no block itself." "JavaScript, a YAML parser"
            local = container "Structurizr Local" "Shows a workspace in a browser to view it and arrange its views, and draws the pictures for documents." "Docker image structurizr/structurizr"
            web = container "techwright web" "The server: the editor in the browser, live editing, spaces and roles, Git, review, approval, frozen releases and the library." "Python, FastAPI, Yjs" {
                editor = component "Editor page" "CodeMirror 6 with Yjs, the file tree, preview, wiki, review and library pages, bundled into one file of the package." "JavaScript, esbuild"
                people = component "People and roles" "Accounts, GitHub sign-in, the roles of each space, and the server's SQLite file." "SQLite"
                live = component "Live documents" "One Yjs document for each open file, shared by everyone editing it, and written to the file when the edits go quiet." "pycrdt"
                saver = component "Saver" "Commits quiet files in their editors' names, pushes them, fetches every remote and brings changes in." "Git"
                changes = component "Changes" "A worktree on its own branch for each change, merged by squashing." "Git worktrees"
                index = component "Index" "The pages, links, tags and tasks of every space, for search, backlinks and queries. A cache beside the files." "SQLite FTS5"
                control = component "Document control" "Review by pull request or review file, approval with a suggested version, release tags, frozen releases and the library." "Python, Git tags"
                githubApp = component "GitHub client" "The GitHub App's API calls: pull requests, comments, merges, releases and installation tokens." "HTTPS, RS256"
                notifier = component "Notifier" "Unread notifications in the page, and the same sent to ntfy." "HTTPS"
                hooks = component "Webhook" "GitHub's push events, through an optional relay, checked by the webhook's secret." "HMAC SHA-256"
            }
            workflows = container "Reusable workflows" "docs-check, docs-site, docs-release and docs-review-due: what a docs repository's GitHub Actions call." "GitHub Actions"
            cache = container "Caches" "Diagram pictures (user cache folder), Structurizr exports, generated chapters and live preview pages (.techwright in the project)." "Files" "Store"
        }

        author -> techwright.cli.commands "Runs techwright commands" "Terminal"
        author -> techwright.local "Views the model and arranges its views" "Browser, HTTP"
        reader -> office "Opens the documents in"
        author -> techwright.vscode "Writes and previews documents in" "VS Code"
        techwright.vscode -> techwright.cli.commands "Starts techwright docx, slides or poster --watch for the open file" "Child process"
        techwright.vscode -> techwright.cli.watch "Shows the served preview from" "HTTP on 127.0.0.1"
        techwright.cli.commands -> techwright.cli.watch "Runs --watch with"
        techwright.cli.watch -> techwright.cli.pipeline "Builds each document and its HTML twin with"
        techwright.cli.watch -> techwright.cache "Keeps the HTML twins in" "Files"
        ci -> techwright.cli.commands "Runs builds and lint checks" "Shell"
        techwright.cli.commands -> techwright.cli.configuration "Loads the project from"
        techwright.cli.commands -> techwright.cli.pipeline "Builds documents with"
        techwright.cli.commands -> techwright.cli.linter "Checks the writing with"
        techwright.cli.commands -> techwright.cli.importers "Imports files with"
        techwright.cli.commands -> techwright.cli.site "Makes sites with"
        techwright.cli.commands -> techwright.cli.scaffold "Starts projects with"
        techwright.cli.commands -> techwright.cli.c4 "Checks, exports and edits models with"
        techwright.cli.commands -> techwright.cli.generators "Runs the content generators with"
        techwright.cli.commands -> techwright.cli.analysis "Counts, checks and compares documents with"
        techwright.cli.analysis -> techwright.cli.linter "Lints the sources with"
        techwright.cli.site -> techwright.cli.generators "Runs the content generators first with"
        techwright.cli.pipeline -> techwright.cli.c4 "Asks for the chapters of a structurizr source"
        techwright.cli.pipeline -> techwright.cli.diagrams "Has the diagrams drawn by"
        techwright.cli.pipeline -> techwright.cli.pandocEngine "Has each output written by"
        techwright.cli.pipeline -> techwright.cli.report "Records what it built in"
        techwright.cli.site -> techwright.cli.pipeline "Prepares each page with"
        techwright.cli.site -> techwright.cli.diagrams "Has the diagrams drawn as SVG by"
        techwright.cli.site -> techwright.cli.runner "Runs pandoc, MkDocs and Astro through"
        techwright.cli.scaffold -> techwright.cli.site "Makes the site project with"
        techwright.cli.diagrams -> techwright.cli.runner "Runs the diagram tools through"
        techwright.cli.diagrams -> techwright.cache "Keeps pictures in" "Files"
        techwright.cli.pandocEngine -> techwright.cli.runner "Runs pandoc and XeLaTeX through"
        techwright.cli.c4 -> techwright.cli.runner "Runs structurizr-cli and Chromium through"
        techwright.cli.c4 -> techwright.local "Starts, and has the views drawn by" "Docker, HTTP"
        techwright.cli.c4 -> techwright.cache "Keeps exports and chapters in" "Files"
        techwright.cli.linter -> techwright.cli.runner "Runs markdownlint and Vale through"
        techwright.cli.importers -> techwright.cli.runner "Converts EMF and WMF pictures through"
        techwright.cli.runner -> techwright.toolImage "Starts a container of" "Docker Engine, WSL 2 on Windows"
        techwright.cli.runner -> techwright.scienceImage "Starts a container of, for a scientific fence, building it first" "Docker Engine, WSL 2 on Windows"
        techwright.scienceImage -> techwright.toolImage "Is built on"
        techwright.cli.commands -> techwright.cli.posters "Builds posters with"
        techwright.cli.commands -> techwright.cli.diagramCli "Draws image files with"
        techwright.cli.posters -> techwright.cli.diagrams "Has its diagram fences and plots drawn by"
        techwright.cli.posters -> techwright.cli.runner "Prints its PDF with Chromium through"
        techwright.cli.diagrams -> techwright.cli.posters "Draws poster blocks in documents with"
        techwright.cli.diagramCli -> techwright.cli.diagrams "Draws with"
        techwright.cli.watch -> techwright.cli.posters "Builds each poster with"
        techwright.cli.commands -> techwright.cli.deck "Builds HTML decks with"
        techwright.cli.watch -> techwright.cli.deck "Shows a deck's slides with"
        techwright.cli.deck -> techwright.cli.posters "Draws each slide with"
        techwright.cli.deck -> techwright.cli.runner "Prints its PDF with Chromium through"
        techwright.cli.posters -> techwright.cli.icons "Draws the icons of blocks with"
        techwright.cli.icons -> registries "Downloads the icon packs from" "HTTPS"
        techwright.toolImage -> techwright.local "Opens the diagrams in headless Chromium" "HTTP on the shared network"
        techwright.toolImage -> registries "Is built from, and site builds download from" "HTTPS"
        techwright.cli.pandocEngine -> office "Writes files for" ".docx, .pptx"

        author -> techwright.web.editor "Edits pages live, starts changes and requests reviews in" "Browser, HTTPS"
        approver -> techwright.web.editor "Comments on and approves controlled documents in" "Browser, HTTPS"
        reader -> techwright.web.editor "Reads pages and the library in" "Browser, HTTPS"
        techwright.web.editor -> techwright.web.live "Sends and receives edits through" "WebSocket"
        techwright.web.editor -> techwright.web.people "Signs in with" "HTTPS"
        techwright.web.live -> techwright.web.saver "Has the written files committed by"
        techwright.web.saver -> github "Pushes and fetches, as the signed-in user" "HTTPS"
        techwright.web.saver -> remotes "Pushes and fetches, with the server's credentials" "SSH, HTTPS"
        techwright.web.changes -> techwright.web.saver "Commits and pushes each change with"
        techwright.web.control -> techwright.web.changes "Merges an approved change with"
        techwright.web.control -> techwright.web.githubApp "Opens pull requests, comments, merges and publishes releases through"
        techwright.web.control -> techwright.cli.pipeline "Freezes an approved version with"
        techwright.web.control -> techwright.web.notifier "Tells reviewers and owners through"
        techwright.web.githubApp -> github "Calls the REST and GraphQL APIs of" "HTTPS"
        techwright.web.people -> github "Signs people in with" "OAuth"
        techwright.web.notifier -> ntfy "Sends notifications to" "HTTPS"
        techwright.web.index -> techwright.web.live "Indexes the pages written by"
        techwright.web.editor -> techwright.web.index "Searches and runs queries with" "HTTPS"
        techwright.web.editor -> techwright.web.control "Requests reviews, comments and approves with" "HTTPS"
        github -> techwright.web.hooks "Sends push events through a relay to" "HTTPS"
        techwright.web.hooks -> techwright.web.saver "Has the pushed branch fetched by"
        github -> techwright.workflows "Runs"
        techwright.workflows -> techwright.cli.commands "Runs check, lint, build, release and site build with" "Shell"
        techwright.workflows -> github "Comments, opens issues, makes releases and publishes Pages on" "HTTPS"
        techwright.cli.runner -> ghcr "Pulls the image whose hash it needs from" "HTTPS"
        techwright.web -> techwright.cli.runner "Builds and previews with" "Python"

        server = deploymentEnvironment "Server" {
            deploymentNode "Home server" "A Linux server on the home network or a VPN." "Ubuntu, Docker Engine" {
                deploymentNode "Reverse proxy" "Serves the server under a name on the home network, with TLS." "Apache or Caddy" {
                    infrastructureNode "Proxy" "Forwards HTTPS and WebSocket to the server's port." "HTTPS"
                }
                deploymentNode "Docker Compose" "deploy/web: the server's container, with the workspace, backups and home folders of the host." "Docker Compose" {
                    containerInstance techwright.web
                    containerInstance techwright.toolImage
                }
            }
        }

        live = deploymentEnvironment "Workstation" {
            deploymentNode "Windows 11 or Linux" "The author's computer." "Windows 11, Ubuntu, Debian" {
                deploymentNode "Python" "The techwright package, installed with pip." "Python 3.10+" {
                    containerInstance techwright.cli
                }
                deploymentNode "Visual Studio Code" "The author's editor, with the techwright extension installed from editors/vscode." "VS Code 1.75+" {
                    containerInstance techwright.vscode
                }
                deploymentNode "Cache folders" "The user cache folder and the project's .techwright folder." "File system" {
                    containerInstance techwright.cache
                }
                deploymentNode "WSL 2 distro" "On Windows only: Docker Engine runs in Ubuntu or Debian under WSL 2. On Linux this level is not there." "Ubuntu, Debian" {
                    deploymentNode "Docker Engine" "Runs every tool in a fresh container." "Docker Engine 27+" {
                        containerInstance techwright.toolImage
                        containerInstance techwright.scienceImage
                        containerInstance techwright.local
                    }
                }
            }
        }
    }

    views {
        systemContext techwright "SystemContext" "techwright, the people who use it and the systems around it." {
            include *
            autoLayout lr
        }
        container techwright "Containers" "What techwright is made of, and where its tools run." {
            include *
            autoLayout lr
        }
        component techwright.cli "Components" "The modules of the techwright command." {
            include *
            autoLayout tb
        }
        dynamic techwright.cli "Build" "How techwright build makes one Word document." {
            author -> techwright.cli.commands "techwright build guide"
            techwright.cli.commands -> techwright.cli.configuration "Loads techwright.yml"
            techwright.cli.commands -> techwright.cli.pipeline "Builds the guide"
            techwright.cli.pipeline -> techwright.cli.diagrams "Draws the diagram fences"
            techwright.cli.diagrams -> techwright.cli.runner "Runs PlantUML, Mermaid and the rest"
            techwright.cli.pipeline -> techwright.cli.pandocEngine "Writes the Word file"
            techwright.cli.pandocEngine -> techwright.cli.runner "Runs pandoc"
            techwright.cli.pipeline -> techwright.cli.report "Records the outputs"
            autoLayout lr
        }
        dynamic techwright.cli "LivePreview" "How the VS Code extension shows a live preview of a Word document." {
            author -> techwright.vscode "Clicks the eye button"
            techwright.vscode -> techwright.cli.commands "techwright docx guide.md --watch"
            techwright.cli.commands -> techwright.cli.watch "Watches guide.md"
            techwright.cli.watch -> techwright.cli.pipeline "Builds guide.docx and its HTML twin"
            techwright.cli.watch -> techwright.cache "Writes the twin to .techwright/preview"
            techwright.vscode -> techwright.cli.watch "Shows the twin, which reloads on every save"
            autoLayout lr
        }
        deployment techwright live "Deployment" "Where techwright runs on an author's computer." {
            include *
            autoLayout lr
        }
        component techwright.web "WebComponents" "The parts of techwright web." {
            include *
            autoLayout lr
        }
        dynamic techwright.web "Approve" "How Approve takes a controlled document from review to a frozen release." {
            approver -> techwright.web.editor "Approves the page, at the suggested version"
            techwright.web.editor -> techwright.web.control "Asks to approve a page"
            techwright.web.control -> techwright.web.githubApp "Merges the pull request"
            techwright.web.control -> techwright.web.changes "Tags the approving commit NUMBER/vX.Y.Z"
            techwright.web.control -> techwright.cli "Builds the frozen files from the tag"
            techwright.web.control -> techwright.web.githubApp "Publishes them as a GitHub Release"
            techwright.web.control -> techwright.web.notifier "Tells the owner"
            autoLayout lr
        }
        deployment techwright server "ServerDeployment" "Where techwright web runs for a team." {
            include *
            autoLayout lr
        }
        styles {
            element "Person" {
                shape person
                background #0b4f8a
                color #ffffff
            }
            element "Software System" {
                background #1168bd
                color #ffffff
            }
            element "External" {
                background #8a8a8a
                color #ffffff
            }
            element "Container" {
                background #438dd5
                color #ffffff
            }
            element "Component" {
                background #85bbf0
                color #000000
            }
            element "Store" {
                shape cylinder
            }
        }
    }
}
