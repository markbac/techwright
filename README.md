<img src="src/techwright/web/static/logo.svg" alt="" width="72" align="right">

# techwright: Markdown technical documentation tools

![License](https://img.shields.io/badge/license-MIT-blue.svg)
![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)

`techwright` turns Markdown technical documentation into **Word (`.docx`)** documents, **PowerPoint (`.pptx`)** decks, **PDF**, **HTML** and **web sites** (MkDocs or Astro + Starlight). It checks the writing and draws every common kind of diagram. It makes posters, with blocks for charts, scales, shapes, protocols and physics. It writes and draws C4 architecture documentation from Structurizr models, imports Word and PowerPoint files, and builds whole sets of documents from one `techwright.yml`. It replaces three earlier tools (`py-doc2docx`, `py-doc2slides`, `py-doclint`) and the `createdocs` build files from `markbac/technical-documentation`.

Pandoc writes every output, and it runs in a container with every other tool, so only Python and Docker need installing. The linter reads the Markdown with its own parser.

The user guide, requirements and architecture are published at **<https://markbac.github.io/techwright/>**, built by techwright itself (`.github/workflows/pages.yml`).

> **Important:** Docker is required for every conversion. On Windows that is Docker Engine in WSL 2, which `techwright setup` installs.

## Commands

| Command | What it does |
|---|---|
| `techwright init` | Start a project: `techwright.yml`, a first document, and optionally a C4 model, templates and a site |
| `techwright new` | Start a legacy document, or number an existing Markdown file, from `doc-numbers.yml` at the repository root |
| `techwright build` | Build every document described in `techwright.yml` (generators, lint, documents, site), or one legacy `createdocs` file with `--legacy` |
| `techwright docx` | Convert Markdown to Word, or with `--watch` rebuild on every save and serve a live HTML preview |
| `techwright slides` | Convert Markdown to PowerPoint, or with `-f html` to an HTML deck with a presenter view; `--watch` shows the deck live |
| `techwright lint` | Check writing style, glossary terms, acronyms, structure, links and project conventions; text, CSV, GitHub, JSON or SARIF |
| `techwright check` | Check a project without building it: `techwright.yml`, sources, templates, the site and lint |
| `techwright generate` | Write the Markdown that `content.generators` makes: glossaries, indexes, traceability, API references |
| `techwright stats` | Count the words, headings, tables, pictures and links of each document |
| `techwright diff` | Compare two versions of documents section by section, or against a Git revision |
| `techwright c4` | Check, export, draw and edit Structurizr workspaces (`c4 up` opens the live editor) |
| `techwright site` | Make and build a web site of the documents with MkDocs or Astro + Starlight |
| `techwright poster` | Build self-contained HTML posters from Markdown, and print them to PDF; `--watch` reloads them on every save |
| `techwright diagram` | Draw one diagram, poster block or `plot` as an SVG, PNG, WebP or PDF file, or every one of a Markdown file; `render_diagram()` does the same from Python |
| `techwright icons` | Download, list and search the icon packs that poster blocks draw with `icon=` |
| `techwright import` | Convert a Word document or a PowerPoint deck to Markdown |
| `techwright template` | Check and list the styles of a Word or PowerPoint template |
| `techwright wave` | Add the Wave Terminal sidebar widget that starts a live preview; inside Wave, every `--watch` preview opens in a Wave pane |
| `techwright tools`, `doctor`, `setup` | Build and check the tool container, and install Docker Engine |
| `techwright migrate` | Create `techwright.yml` from legacy `createdocs` build files |
| `techwright web` | Serve techwright in the browser: a project explorer with drag-and-drop upload, an editor with live preview, a page for diagrams alone, and convert, build and lint jobs. For you alone, or for a team with accounts, GitHub sign-in, roles and notifications (see [techwright web](docs/user/reference/web.md)). See [deploy/web](deploy/web/README.md) for running it on a Docker server of your own |

The old commands `py-doc2docx`, `py-doc2slides`, `py-doclint` and `py-c4-exporter` still work and print a one-line note naming their replacement.

> **Note:** techwright was called py-doc. The `py-doc` command, `py-doc.yml`, the `PY_DOC_*` and `PYDOC_*` settings and `import py_doc` all still work. See [Renamed from py-doc](docs/user/reference/legacy.md#renamed-from-py-doc).

## Install

```bash
git clone https://github.com/markbac/techwright.git
cd techwright
pip install -e .            # Python 3.10 or later
techwright setup                # install Docker Engine (in the WSL distro on Windows) if you have not
techwright tools build          # build the tool image (several GB, 5 to 30 minutes the first time)
techwright doctor               # check that everything works
```

A few scientific fences (`molecule`, `smith`, `plasmid` and others) are drawn in an optional second image, the science image. It is built the first time a document uses one, or ahead of time with `techwright tools build --science`.

On Windows, `.\scripts\update.ps1` does all of that in a virtual environment of techwright's own (`.venv`). Run `.\scripts\update.ps1` after every pull: it installs any new dependencies, rebuilds the tool image when it changed, and checks that everything works. When VS Code is there, it also installs or updates the [VS Code extension](editors/vscode/README.md). When Wave Terminal is there, it adds techwright's preview widget to Wave's sidebar (`-NoWave` skips it).

Linux and Windows are supported. See [Installation](docs/user/how-to/install.md) for the tool container, proxies and offline machines.

**With the other dev tools:** [devtools-installer](https://github.com/markbac/devtools-installer) installs and updates techwright on a Windows dev PC, in WSL or in a Windows folder, together with groma, codelens and the rest.

## Quick start

```bash
techwright init my-docs --name "Pump Controller" --c4 --site mkdocs -y
cd my-docs
techwright check                                # the project and the writing, without building
techwright build                                # build/overview.docx, build/architecture.docx, ...
techwright c4 up architecture/workspace.dsl     # arrange the C4 views in Structurizr; Ctrl+C stops it
techwright site build                           # site/build/index.html
```

While writing, `techwright docx guide.md --watch` (or `slides`, or `poster`) builds on every save and keeps a live preview open in the browser, with every diagram drawn. The [VS Code extension](editors/vscode/README.md) runs it for the open file and shows the preview beside the editor. It also highlights techwright's directives, rich tables and every diagram fence, folds techwright's blocks and has snippets for them. In [Wave Terminal](docs/user/reference/projects.md#wave-terminal), the preview opens in a Wave pane beside the terminal (`--no-wave` keeps the browser).

## Documentation

techwright documents itself with techwright. The sources are in [`docs/`](docs), and the [`techwright.yml`](techwright.yml) at the root of this repository builds them: `techwright build` for Word, HTML and PDF, `techwright site build` for the web site.

- **User guide**: [introduction](docs/user/index.md), [installation](docs/user/how-to/install.md), [projects and `techwright.yml`](docs/user/reference/projects.md), [writing](docs/user/reference/writing.md) (with [rich table cells](docs/user/reference/writing.md#rich-table-cells) of paragraphs, lists, merged cells and diagrams), [outputs and templates](docs/user/reference/outputs.md), [importing](docs/user/how-to/import.md), [C4 architecture](docs/user/how-to/c4.md), [linting](docs/user/reference/lint.md), [web sites](docs/user/how-to/sites.md), [the Python API and troubleshooting](docs/user/reference/api.md), [legacy build files and document numbers](docs/user/reference/legacy.md), [generators, the build pipeline and analysis](docs/user/reference/pipeline.md), [posters](docs/user/reference/posters.md), [writing a poster](docs/user/tutorials/writing-a-poster.md), [writing a document](docs/user/tutorials/writing-a-document.md), [writing a slide deck](docs/user/tutorials/writing-slides.md).
- **[Requirements](docs/requirements/00_introduction.md)**: what techwright must do and how well, with the status of every requirement and the open issues.
- **[Architecture](docs/architecture/index.md)**: how techwright is built, with C4 chapters generated from [its Structurizr model](docs/architecture/model/workspace.dsl), and the decisions behind it.
- **[Examples](examples/README.md)**: a small project that uses every feature, with a command for each output.
- **[Bundle audit](docs/bundle-audit.md)**: notes on the original scripts.

## Layout

```
src/
├── techwright/
│   ├── app.py            # the techwright command
│   ├── init.py           # techwright init
│   ├── new.py            # techwright new
│   ├── cli.py            # techwright docx (and the old py-doc2docx)
│   ├── slides_cli.py     # techwright slides (and the old py-doc2slides)
│   ├── _cli.py           # options, output paths, batch conversion and --watch shared by both
│   ├── convert.py        # DocxConverter and SlidesConverter, one file through pandoc, and its HTML preview twin
│   ├── config.py         # techwright.yml model and validation
│   ├── build.py          # joins a document's sources and renders it
│   ├── directives.py     # includes, conditions and variables
│   ├── pandoc/           # the pandoc command, Word and PowerPoint finishing, Lua filters
│   ├── diagrams/         # diagram fences to pictures; poster blocks in documents (blocks.py); the written
│   │                     #   forms of the specialist fences (declarative.py) and their runners (tools/)
│   ├── c4/               # Structurizr workspaces: model, chapters, pictures, live editor
│   ├── site/             # web sites: pages, navigation, MkDocs and Starlight engines
│   ├── docx_import.py    # Word to Markdown
│   ├── pptx_import.py    # PowerPoint to Markdown
│   ├── runtime/          # the tool container: image, runner, doctor, setup; science/ is the optional science image
│   ├── markdown/         # parser and front matter, used by the linter
│   ├── lint/             # rules, structure rules, markdownlint, Vale, JSON and SARIF output
│   ├── generators/       # content generators and techwright generate
│   ├── analysis/         # techwright stats, check and diff
│   ├── migrate.py        # createdocs to techwright.yml
│   ├── report.py         # the JSON build report
│   ├── poster*.py        # techwright poster: the page, settings, themes and fonts (poster.py ...), the shared
│   │                     #   drawing core (poster_svg.py), maths (poster_math.py), the blocks (poster_blocks,
│   │                     #   poster_scales, poster_embedded, poster_shapes, poster_space) and plot (poster_plot.py)
│   ├── diagram_api.py    # render_diagram(): one diagram or block as SVG, PNG, WebP or PDF
│   ├── diagram_cli.py    # techwright diagram, on diagram_api
│   ├── icons.py          # the icon packs of poster blocks; icons_cli.py is techwright icons
│   ├── deck.py           # an HTML deck: the slides of a deck as one self-contained page
│   ├── watch.py          # the --watch loop and preview server of poster, docx and slides
│   ├── web/              # techwright web: the server, its page, and people.py for sign-in, roles and notifications
│   ├── hub/              # the server's people: accounts, sessions, roles in spaces, notifications, GitHub sign-in
│   └── wave.py           # Wave Terminal: the preview in a Wave pane, the sidebar widget, doctor's line
├── py_doc/               # old import names, kept as aliases: py_doc is techwright's name before the rename
├── pydoc2docx/
├── pydoc2slides/
└── pydoclint/
editors/vscode/           # VS Code extension: the --watch live preview, highlighting, folding and snippets
editors/web/              # the web editor's sources: CodeMirror 6, bundled into web/static/editor.js (npm run build)
docs/                     # techwright's own user guide, requirements and architecture
examples/                 # a project that uses every feature
tests/
```

## Running tests

```bash
pip install -e ".[dev]"
python -m pytest
ruff check .
techwright lint docs --strict
cd editors/vscode && npm ci && npm run lint && npm test   # the VS Code extension
cd editors/web && npm ci && npm test && npm run check  # the web editor, and that its bundle is up to date
```

CI runs on Linux and Windows with Python 3.14, the newest supported. Python 3.10, the oldest supported, is not tested in CI. macOS is not supported.

The tests run the tools on the host. So a second workflow, `Tool image`, builds the tool container and the science image, and draws every diagram type and the example posters with them. It runs when the image definition or the diagram code changes, every Monday, and by hand from the Actions tab.

## License

Licensed under the [MIT License](LICENSE).
