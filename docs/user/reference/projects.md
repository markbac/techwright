---
title: "Projects"
type: reference
topic: documents
status: Draft
owner: markbac
review_due: 2027-06-30
---

# Projects

A techwright project is a folder with a `techwright.yml` that lists its documents. `techwright build`, `techwright lint`, `techwright c4` and `techwright site` find the nearest `techwright.yml` above the current folder, or take `--config`.

## Starting a project

`techwright init` makes a project in the current folder, or in the folder it is given:

```bash
techwright init                                   # asks for the name and the options, in a terminal
techwright init docs-project --name "Pump Controller" --c4 --site mkdocs -y
```

| Option | What it adds |
|---|---|
| `--name NAME` | The project name (default: the folder name) |
| `--c4` | `architecture/workspace.dsl`, a C4 model, and a document generated from it |
| `--templates` | `templates/reference.docx` and `reference.pptx`: pandoc's own, with techwright's callout styles in the Word one and without its sample text. They need the tool container |
| `--site mkdocs` or `--site starlight` | A site section in `techwright.yml` and the site project in `site/` |
| `--blueprint NAME` | The structure of a blueprint: its skeleton pages, the folders of its page types and `blueprint:` in `techwright.yml`. `diataxis`, `para`, or the path of a blueprint folder. See [Blueprints](blueprints.md) |
| `-y`, `--yes` | Ask nothing: what is not given is left out |

It always writes `techwright.yml`, with a comment on every setting, and `docs/overview.md`, a first document with YAML front matter, and adds `build/`, `.techwright/` and `.structurizr/` to `.gitignore`. In a terminal, `init` asks for what the options do not say, and with `--yes` or in a script it asks nothing.

A folder that already has a `techwright.yml` is refused and left as it is. A file that is already there is kept and named, never replaced. The new project lints clean and builds at once, and `init` ends with the commands to run next.

## The configuration file

One file describes documents, outputs, lint policy, C4 settings and the site. Paths are relative to the file. Every key is checked when the file loads, so a typo is an error that names its place, such as `documents.guide.sources[1].page_brek`.

```yaml
project:
  name: Technical documentation

outputs:                       # defaults for every document
  docx:
    template: templates/Template.docx
    dir: build                 # where documents go unless they set a path
  pptx:
    split_level: 2

documents:
  c4-guide:
    title: C4 Architecture Modelling
    author: Mark Bacon
    version: "1.0.4"
    document_number: GD-001
    status: Proposed
    keywords: [architecture, C4]
    sources:
      - index.md
      - file: 01-foundations.md
        heading_offset: 0      # shift every heading level (kept within 1 to 6)
        page_break: true       # start on a new page, or a new slide
        title: Foundations     # replaces the first heading, or adds one
        site_path: basics/foundations  # its page on a site (default: its place below the sources' folder)
      - {file: draft.md, include: false}
    variables: {version: "1.0"}
    conditions: {internal: false}
    outputs:
      docx: {path: build/guides/c4-guide.docx}
      pptx: {}                 # also build a deck
  api:
    sources:
      - api/index.md
      - {collection: endpoints, page_break: true}   # every file of a collection, in order

collections:                   # named sets of source files, for any document to take in
  endpoints: [api/endpoints/*.md]   # a pattern adds its files sorted by path

bundles:                       # several documents in one output, each starting on a new page
  handbook:
    title: Sensor handbook
    documents: [c4-guide, api]
    outputs: {pdf: {}}

site:                          # a web site of the documents: see the web sites chapter
  engine: mkdocs
  dir: site

diagrams:
  mermaid:                     # Mermaid configuration of every Mermaid diagram
    look: classic
    theme: neutral
  theme: print                 # the theme of poster blocks (cards, chart...) in documents

poster:                        # settings for every poster: see the posters chapter
  theme: brand/poster-theme.yml
  logo: brand/logo.svg

posters:                       # HTML posters that `techwright poster` builds
  launch:
    source: posters/launch.md
    orientation: landscape
    footer: {qr: "https://example.com/launch"}

spaces:                        # folders with roles of their own in techwright web: see the techwright web chapter
  design:
    path: design
    roles: {approver: [alice], author: [bob]}

lint:
  exclude: [drafts]
  rules:
    DOC001: error              # error, warning, info or off
    DOC002: off
  glossary:
    Kubernetes: [k8s]
  phrases:
    utilise: use
  acronyms:
    min_length: 3
    allowed: [SBOM]
    scope: document            # a definition in an earlier file of the same document counts
  limits:
    sentence_words: 40
```

- **Documents** join their sources in order. Properties come from the configuration, then from the first source's front matter, then from its first heading. A document builds the formats listed under `outputs`, or Word if none is listed.
- **Output options** per format: `template`, `allow_missing_template`, `name`, `placeholder_prefix`, `marker` and `toc` for Word, `split_level` and `footer` for PowerPoint, `template`, `toc`, `name` and `number_sections` for PDF and HTML, and `heading_numbers` for every format. A document's value overrides the default. The [outputs chapter](outputs.md) has the details.
- **Lint** settings extend the built-in glossary, phrases and allowed acronyms. The [linting chapter](lint.md) has every setting.
- **C4**: `c4.cli`, `c4.image` and `c4.port` say how Structurizr runs. See the [C4 chapter](../how-to/c4.md).
- **Diagrams**: `diagrams.mermaid` is Mermaid configuration for every Mermaid diagram, in documents, sites and posters, such as `look`, `theme`, `layout` or `flowchart: {curve: linear}`. A diagram's own front matter wins, key by key. See [Diagrams](writing.md#diagrams). `diagrams.theme` is the theme poster blocks are drawn in when a document uses them, `print` unless set. See [Poster blocks in documents](writing.md#poster-blocks-in-documents).
- **Reports**: `reports.path` writes the JSON build report of every build.
- **Posters**: `posters` lists the posters `techwright poster` builds, each with its `source`, `output` and settings, and `poster` holds settings for every poster, such as the company colours and logo. See the [posters chapter](posters.md).
- **Collections** name sets of source files: a list of files and patterns such as `docs/guide/*.md` or `docs/**/*.md`. A document takes one in with `{collection: name}`, which can carry `heading_offset` and `page_break`. The same file can be in several collections and documents.
- **Bundles** build several documents as one output, beside their own outputs. A bundle lists its `documents` and can set the same properties, `outputs`, `variables` and `conditions` as a document. Its own properties come first, then the first document's front matter. Each document after the first starts on a new page. `techwright build handbook` builds one bundle. A bundle is not on the site unless `site.documents` names it.
- **Content generators** (`content.generators`) write Markdown files from other sources before the build, and **build** settings (`build.lint`, `build.lint_report`, `build.site`, `build.generate`) say what `techwright build` does around the documents. Both are in [Generators, the build pipeline and analysis](pipeline.md).

## Building

```bash
techwright build                      # every document, then every poster
techwright build c4-guide -f pptx     # one document, one format
techwright build launch               # one poster, by its name under posters:
techwright build -f poster            # only the posters
techwright build --var version=2.1 --condition internal=true
techwright build --keep-going         # list every broken diagram, not just the first
techwright build --lint --site        # generate, lint, build the documents, then the site
techwright build --combine all.pdf    # every document as PDF, joined into one file
```

`--var` and `--condition` win over the values in the file. A document that fails does not stop the others: each failure is named, a summary follows, and the exit status is `1`. The generators, lint and site steps around the documents are described in [the build pipeline](pipeline.md#the-build-pipeline).

`--combine FILE` builds every document as a PDF, whatever formats it lists, and joins them into `FILE` in the order of `techwright.yml`. Each document becomes a bookmark, with its own headings as bookmarks below it, and the file opens with the bookmarks showing. Each document keeps its own title page, contents and page numbers. Bundles are left out, as they repeat their documents. In techwright web, a project's menu has the same as Export as one PDF.

## Converting single files

`techwright docx` and `techwright slides` convert files without a `techwright.yml`:

```bash
techwright docx Technical_Specification.md -o Technical_Specification.docx
techwright docx Technical_Specification.md -t Template.docx
techwright docx docs/ -o dist/docx/              # a whole folder, structure kept
techwright slides talk.md -o talk.pptx
techwright slides talk.md -t Corporate.pptx --split-level 1
techwright docx Technical_Specification.md --watch   # build on every save, with a live HTML preview
```

| Option | Commands | Description |
|---|---|---|
| `input` | both | A Markdown file, or a folder searched for `.md` and `.markdown` files in any capitalisation |
| `-o`, `--output` | both | The output file, or a folder. A folder (an existing one, or a path ending in `/`) gets `<name>.docx` or `<name>.pptx` inside it |
| `-t`, `--template` | both | A reference `.docx` or `.dotx` (Word), or `.pptx` or `.potx` (PowerPoint). `-r`, `--reference` is the old slides name |
| `--allow-missing-template` | both | Warn and use a blank document if the template file is missing (default: fail) |
| `--split-level N` | slides | Start a new slide at each heading up to level N (default 2) |
| `--watch` | both | Build again on every save, and serve an HTML preview of each file that reloads itself (Ctrl+C stops) |
| `--port N` | both | With `--watch`, the local port to serve the preview on (default: a free one) |
| `--no-open` | both | With `--watch`, do not open the browser or a Wave pane |
| `--wave`, `--no-wave` | both | With `--watch`, open the preview in a [Wave Terminal](#wave-terminal) pane, or in the browser even inside Wave |
| `-q`, `-v` | both | Only warnings and errors, or debug detail |
| `--version` | both | Print the version |

A file that uses `[[IF:]]` needs its conditions defined, and only `techwright build` can set them, so build such a file as a document of a `techwright.yml`. For a folder of files:

- Hidden folders and `node_modules`, `venv`, `env`, `site-packages`, `__pycache__`, `dist`, `build` and `vendor` are skipped, and so is an output folder inside the input.
- One bad file does not stop the rest. Each failure is printed on stderr, a summary follows, and the exit status is `1` if anything failed.
- Two sources that would write the same output (`a.md` and `a.markdown`) are refused before anything is converted.
- The input is checked before any folder is created, so a typo leaves nothing behind.

### Live preview

`--watch` builds the files, then builds them again whenever a source below their folder changes. A source is the Markdown, an included file, a picture, a diagram source or the template. For each `.docx` or `.pptx` it also writes an HTML twin of the same Markdown, to `.techwright/preview/` below the input's folder. It serves the twins on this computer only. The page in the browser reloads after each build, and a build that fails shows its error over the last good page.

- A document open in Word or PowerPoint cannot be written, so it is left as it is, with a warning, and its preview is still updated.
- The twin shows page breaks as dashed lines, speaker notes in boxes and columns side by side. The twin of a deck shows each slide as a numbered 16:9 box, split as PowerPoint splits it.
- The twin is a preview, not an output. Build HTML with `techwright build` and `outputs: html`.

`techwright preview FILE` is the preview without the outputs. It writes only the preview page, to a temporary folder that goes when it stops, so nothing is left beside the Markdown. `--kind` is `document` (the default), `deck` or `poster`. The address is printed at once, and the page reloads when the first build is done.

It keeps Python and the tool container connection between builds, and it reads the variables, conditions and Mermaid settings of techwright.yml as `techwright build` does. With `--stdin`, each line of standard input such as `{"file": "deck.md", "kind": "deck"}` moves the preview to another file, and it stops when standard input closes. Editors use this.

```bash
techwright preview guide.md                 # the guide as a document, in the browser
techwright preview deck.md --kind deck      # a slide deck
```

The [VS Code extension](writing.md#vs-code-preview) runs `techwright preview` for the open file and shows the preview beside it.

### Wave Terminal

[Wave Terminal](https://www.waveterm.dev/) can show a web page in a pane of its own. Inside Wave, the live preview opens in such a pane, beside the terminal, not in the browser. It reloads on every save, as in the browser. This works for `techwright docx`, `slides`, `poster` and `diagram` with `--watch`, and for `techwright preview`.

You need:

- Wave Terminal, installed and running.
- `wsh`, Wave's own command. Wave puts it on the `PATH` of its terminals, and installs it in the WSL and Secure Shell (SSH) connections it manages.
- techwright, and Docker for the tool container, as for any build.

Start a preview in a Wave terminal as anywhere else:

```bash
techwright docx guide.md --watch            # inside Wave: the preview opens in a Wave pane
techwright preview deck.md --kind deck      # the same, without writing the outputs
techwright poster sn100 --watch --wave      # a Wave pane, even when techwright cannot tell it is in Wave
techwright docx guide.md --watch --no-wave  # the browser, even inside Wave
```

techwright knows it is inside Wave when `TERM_PROGRAM` is `waveterm` or `WAVETERM` is set. Wave sets both. It then runs `wsh web open` with the preview's address. The next preview in the same Wave tab replaces that pane, so a restart does not open a second one. Moving `techwright preview` to another file keeps the same pane.

To keep the browser, use `--no-wave`, or set `TECHWRIGHT_NO_WAVE=1` to turn the Wave pane off for every command. `--no-open` opens neither.

#### The sidebar widget

The widget is a "techwright" button in Wave's sidebar: a page of lines in techwright's indigo. Wave draws only its own set of icons, so this is the nearest to techwright's logo. It opens a terminal pane that runs `techwright wave pick`. That lists the Markdown files in the folder and below it, and asks which one to preview. You answer with a number, a file, or a folder to look in.

It then asks whether the file is a document, slides or a poster, with a guess from the front matter, and starts `techwright preview`, which opens the preview pane beside it. Wave's widgets cannot pass a file, so `techwright wave pick FILE` skips the question when run by hand.

On Windows, `.\scripts\update.ps1` adds the widget when Wave is installed, and updates it when it changes. Elsewhere, add it yourself:

```bash
techwright wave widget                       # print it, to paste into widgets.json
techwright wave widget --install             # add it to ~/.config/waveterm/widgets.json, after asking
techwright wave widget --install --folder ~/docs   # its terminal starts in ~/docs
```

`--install` keeps every other widget, and adding it twice leaves one. Wave reads the file again at once. The terminal starts in your home folder unless `--folder` names another.

#### WSL and SSH

- **Windows.** techwright and Wave are on the same PC, so the pane shows the address as it is.
- **WSL.** techwright in a WSL connection serves on 127.0.0.1 inside WSL. WSL 2 passes that port to Windows by default, so the pane shows it. If `localhostForwarding=false` is set in `.wslconfig`, the pane stays blank. Remove that line, then run `wsl --shutdown`. Add the widget from Windows, as Wave's settings are there, or name the folder with `--config-dir /mnt/c/Users/YOU/.config/waveterm`.
- **SSH.** The address is on the remote machine, and Wave's window cannot reach it. techwright opens no pane. It prints the address and the `ssh -L` port forward that shows it, and the preview goes on.

#### Troubleshooting Wave

- **The pane does not open.** techwright prints `not opened in a Wave pane:` and the reason, then opens the browser. The preview goes on either way.
- **`wsh` not found.** Open a new terminal in Wave. For a WSL or SSH connection, connect again from Wave, which installs `wsh` there. It asks first unless `conn:askbeforewshinstall` is `false`.
- **The pane is blank.** Wave cannot reach the address. See WSL and SSH above.
- **A second pane opens each time.** techwright remembers the pane for each Wave tab. A preview started in another tab, or after the pane was closed, opens a new one.
- **The widget is missing after an update.** `update.ps1` prints a note when it cannot add it, such as for a `widgets.json` that is not valid JSON. It leaves such a file as it is. Fix the file, then run `.\scripts\install-wave-widget.ps1`. `-NoWave` skips the step.
- **What `techwright doctor` says.** Inside Wave it adds a `wave` line: `ok` with Wave's version when `wsh` answers, or `WARN` with the fix when it does not. A Wave problem never makes `doctor` fail. Outside Wave there is no `wave` line.

The old commands `py-doc2docx`, `py-doc2slides` and `py-doclint` still work and print a one-line note naming their replacement. `-q` hides the note.

## File names and versions

- **File names**: the default is exactly the path given. `name: "{name}-{version_safe}"` on any output makes `guide-1_2_3.docx`. The fields are `{name}` (the file name it would have had), `{version}` (an error when there is no version) and `{version_safe}` (dots become underscores, no version gives `x_x_x`).
- **Version from Git**: `version: git`, in the configuration or the front matter, is `git describe --tags --always` of the project folder. Outside a repository, or without a commit, the build fails instead of inventing a version.
- **Status templates**: with `status: Draft` and `template: Template.docx`, `Template_Draft.docx` (then `Template_draft.docx`) is used when it exists, else the base template, and the log says which. The same rule applies to PowerPoint, LaTeX and HTML templates.

## Build report

`techwright build --report build.json`, or `reports: {path: build.json}` in `techwright.yml`, writes a JSON report of the build:

- the techwright version, the image tag and id, and the version of each tool used;
- each document with its sources (words, sentences, paragraphs and `[[LISTTABLE]]` tables) and its outputs (size and SHA-256);
- the icons each poster uses, with their pack and licence;
- every diagram: type, file, line, and whether the cache served it;
- template problems, and every warning with file and line.
 Keys are in a fixed order and there are no times unless you pass `--timestamps`, which also adds the render time of each diagram. The report is written when the build fails too, with `status: failed` and the error. Word and PowerPoint files contain the time they were written, so their checksums differ between builds. The schema is `techwright/report.schema.json`.
