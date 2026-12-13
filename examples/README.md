# techwright examples

A small project to try every part of `techwright` on. It documents a generic IoT product, the SN-100 sensor node, which measures temperature and humidity and publishes the readings over MQTT. It has Markdown sources, a `techwright.yml`, Word, PowerPoint and HTML templates, lint rules and a Structurizr model. Copy the folder and change it into your own project.

## Before you start

1. Install `techwright` (Python 3.10 or later) from the repository root:

    ```bash
    pip install -e .
    ```

1. Install Docker Engine if you have not (on Windows this needs WSL 2 with Ubuntu or Debian already installed):

    ```bash
    techwright setup
    ```

1. Build the tool image once. It holds pandoc, Mermaid, PlantUML, Graphviz, xelatex, Inkscape and Structurizr, so nothing else needs installing. Docker must be running. On Windows that means Docker Engine inside a WSL 2 distribution, not Docker Desktop. `techwright doctor` tells you what is missing.

    ```bash
    techwright tools build        # slow the first time, with progress shown
    techwright doctor             # checks that the image works
    ```

1. Work from this folder. `techwright` finds `techwright.yml` here and writes to `build/`:

    ```bash
    cd examples
    ```

What needs Docker: Word, PowerPoint, PDF and HTML output, every diagram type, drawing the views of a model, exporting a `.dsl` workspace, `c4 up` and the web site. What does not: `lint` with the built-in rules, `template check|show|diff|usage`, `import`, and `c4 check` and `c4 export -f markdown` on `architecture/workspace.json`.

## What is here

| Path | What it shows |
|---|---|
| `techwright.yml` | Five documents, output defaults, per-document variables and conditions, file naming, the build report, C4, lint and site settings. Every setting has a comment |
| `site/` | The MkDocs site project: `mkdocs.yml` (yours to change) and `techwright-nav.yml` (written by `techwright site`) |
| `docs/guide/` | The guide, in five files: front matter and document properties, variables, conditions, nested includes, every callout style, all heading levels, block quotes, captions, lists, a rich table with a header row, nested and numbered lists, merged cells and a diagram in a cell (`[[LISTTABLE]]`), task lists, footnotes, definition lists, maths, code includes, a landscape section, page breaks, an appendix with a shifted heading level, links between chapters. `DRAFT.md` is listed with `include: false` |
| `docs/guide/05_diagram_types.md` | One example of every other diagram type: blockdiag, actdiag, seqdiag, nwdiag, packetdiag, ditaa, wavedrom, bytefield-svg, wireviz, railroad, pikchr, vega, vega-lite, bpmnt (BPMN, drawn by bpmn-text) and archt (architecture, drawn by arch-text). Graphviz, Mermaid and PlantUML are in `docs/guide/02_design.md` |
| `docs/datasheet.md` | A short datasheet that includes the diagram chapter, to try the datasheet template (`@@` placeholders) and the LaTeX template |
| `docs/release-notes.md` | A short document whose version comes from Git (`version: git`) |
| `docs/interfaces.md` | Interface specifications for a sample library system (OpenAPI, AsyncAPI, gRPC and GraphQL), each included from its own file in `docs/includes/apis/`, and a PlantUML use case diagram |
| `docs/deck/slides.md` | The deck: section slides, bullets, columns, incremental lists, both kinds of speaker notes, diagrams, a picture, a table, maths, callouts, code, an include, a condition, a page break |
| `poster/` | One-page HTML posters, listed under `posters:` in `techwright.yml`. Between them they use every poster setting and block, and every diagram the tool container draws. `poster.md` is portrait in the default theme, with a picture, a Mermaid diagram, charts, the poster blocks and a QR code, all set in its front matter. `landscape.md` has the words and the layout (`orientation: landscape`) in its front matter. The company's look is in `techwright.yml`: its theme (`brand/example-instruments.yml`, a made-up company with its logo), embedded fonts, header and footer. It has a gallery and steps. `release.md` uses the dark theme, a two-series chart and a `{{version}}` variable. `reliability.md` is a three-column A0 report in the print theme, with PlantUML, Graphviz, Vega-Lite and ditaa, includes, conditions and `version: git`. They are outside `docs/` because a poster is not a chapter of the guide |
| `showcase/` | A project of its own: nine posters, each for a made-up organisation with its own theme, colours, fonts and logo under `brands/`, on subjects from an IoT sensor and a weather station to quantum mechanics, the Hertzsprung–Russell diagram, calculus and glaciation. Every page is filled, with `fill: spread`. Run `techwright poster` in that folder. See its [README](showcase/README.md) |
| `docs/includes/` | Files pulled in with `[[INCLUDE:]]` and `[[INCLUDE-CODE:]]` |
| `templates/sensor.docx` | The Word template: logo, title page with `Replace-with-*` placeholders, header, footer with page numbers, callout styles, a `Lead Paragraph` style, `Highlight Yellow` and `Highlight Grey` character styles, `[[INSERTCONTENT]]` where the body goes |
| `templates/sensor_Draft.docx` | The same template with a red "DRAFT" header. A document with `status: Draft` uses it without being told to |
| `templates/sensor.pptx`, `sensor_Draft.pptx` | The PowerPoint template, and the one a `status: Draft` deck uses. Coloured titles and a `{{VERSION}}` shape on the master, filled in when the deck is built |
| `templates/datasheet.docx` | A Word template with its own placeholder prefix (`@@Title`) and body marker (`<<BODY>>`) |
| `templates/report.tex`, `report_Draft.tex` | A LaTeX template for PDF output with its own colours, and a twin with a DRAFT watermark for `status: Draft` |
| `templates/doc.css`, `doc_Draft.css` | The stylesheet for HTML output (`techwright`'s own plus company colours), and the red-banner one a `status: Draft` document uses |
| `templates/make_templates.py` | Regenerates the templates, the logo and `word/design_review.docx` |
| `architecture/workspace.dsl`, `workspace.json` | The same Structurizr model twice. The JSON needs no Java or Docker |
| `docs/userdocs`, `docs/requirements`, `docs/arc42`, `docs/notes` | Spaces with the Diátaxis, requirements, arc42 and PARA blueprints |
| `structure-rules.yaml`, `vale-rules.yml`, `.markdownlint.yaml` | Rule files used by `techwright lint` |
| `word/design_review.docx` | A Word file to try `techwright import` on |

The diagram chapter is part of the guide (`docs/guide/05_diagram_types.md`) and of the datasheet, so `techwright build guide` draws every diagram type: blockdiag, actdiag, seqdiag, nwdiag, packetdiag, ditaa, wavedrom, bytefield-svg, wireviz, railroad, pikchr, vega, vega-lite, bpmnt, archt, Graphviz, Mermaid and PlantUML. All of them are installed in the tool image. `graphviz` and `puml` are accepted as other names for `dot` and `plantuml`. See the Writing chapter of the user guide (`docs/user/reference/writing.md`).

## Quick start

Run these in order from this folder. Each line says what it makes.

```bash
techwright build guide                                   # build/guide-v1.0.docx, guide.pdf, guide.html
techwright build datasheet                               # build/datasheet-1_0.docx and datasheet.pdf
techwright build deck                                    # build/deck.pptx, and build/deck.html and deck.pdf: the HTML deck
techwright build release-notes                           # build/release-notes-<git version>.docx, needs a Git commit
techwright build architecture                            # build/architecture.docx and architecture.html
techwright build interfaces                              # build/interfaces.docx and interfaces.html
techwright build api-reference                           # REST and event API reference from the YAML: .docx, .html and two HTML pages
techwright poster                                        # build/sensor-node.html, release.html, reliability.html, build/posters/commissioning.html and .pdf
techwright poster reliability --watch                    # build it again on every save, and reload it in the browser
techwright build deck -f html                            # build/deck.html and deck.pdf: the HTML deck alone
techwright diagram poster/engineering.md -o build/images --format png   # every diagram and block of a poster, as files
techwright icons search router                           # the names of the icons that icon= takes
techwright poster poster/release.md --theme print        # poster/release.html, the file alone, in the low-ink print theme
techwright import word/design_review.docx -o imported    # imported/design_review.md and imported/design_review/
techwright docx imported/design_review.md                # imported/design_review.docx: the round trip
techwright import build/deck.pptx -o imported            # imported/deck.md: the deck back as Markdown
techwright site init                                     # site/mkdocs.yml, once
techwright site build                                    # site/build/index.html: the guide, datasheet and architecture as a site
```

`techwright import` needs the Word or PowerPoint file as its argument, so a bare `techwright import` prints a usage error. The sample files are `word/design_review.docx` and the deck you built.

## Which command makes which output

| Command | Reads | Writes |
|---|---|---|
| `techwright build guide` | `docs/guide/*.md`, `docs/includes/`, `templates/sensor.docx` (or `sensor_Draft.docx`), `templates/doc.css` | `build/guide-v1.0.docx`, `build/guide.pdf`, `build/guide.html` |
| `techwright build datasheet` | `docs/datasheet.md`, `templates/datasheet.docx`, `templates/report.tex` | `build/datasheet-1_0.docx`, `build/datasheet.pdf` |
| `techwright build deck` | `docs/deck/slides.md`, `templates/sensor.pptx` (or `sensor_Draft.pptx`) | `build/deck.pptx`, and the HTML deck `build/deck.html` with its PDF |
| `techwright build architecture` | `architecture/workspace.json`, `docs/includes/audience.md`, `docs/architecture-overview.md` | `build/architecture.docx`, `build/architecture.html` (chapters generated from the model, with an element catalogue the overview's `[[c4:…]]` links lead to) |
| `techwright build api-reference` | `docs/includes/apis/library-openapi.yaml`, `library-asyncapi.yaml`, through the `openapi` and `asyncapi` generators | `build/api-reference.docx`, `build/api-reference.html`, `build/api/rest-api.html` (Redoc), `build/api/events-api.html` (AsyncAPI) |
| `techwright build interfaces` | `docs/interfaces.md`, `docs/includes/apis/`, `templates/sensor.docx` (or `sensor_Draft.docx`), `templates/doc.css` | `build/interfaces.docx`, `build/interfaces.html` |
| `techwright import` | `word/design_review.docx`, `build/deck.pptx` | Markdown and pictures in `imported/` |
| `techwright poster` | `poster/*.md`, `poster/brand/` | One HTML page for each poster in `build/`, and the PDFs they ask for |
| `techwright diagram` | A Markdown file, or one diagram or block | SVG, PNG, WebP or PDF files |
| `techwright site build` | The sources of the guide, datasheet and architecture, `site/mkdocs.yml` | Pages in `site/docs/<document>/`, navigation in `site/techwright-nav.yml`, the site in `site/build` |

Every build also writes `build/report.json`, with the tools and versions used, each source, each output with its SHA-256, and each diagram.

## Build the outputs

Run these from this folder, in this order the first time.

```bash
# Word, PDF and HTML of the guide (the formats in techwright.yml)
techwright build guide

# One format at a time
techwright build guide -f docx        # build/guide-v1.0.docx
techwright build guide -f pdf         # build/guide.pdf
techwright build guide -f html        # build/guide.html

# The internal version of the guide, with another version number
techwright build guide -f docx --condition internal=true --var version=1.1

# The staff version: the [[IF: audience == staff]] text appears
techwright build guide -f html --condition audience=staff

# The datasheet, with all its diagram types
techwright build datasheet

# PowerPoint deck: a section slide per first-level heading, a slide per second-level heading
techwright build deck                 # build/deck.pptx

# Architecture chapters generated from the C4 model
techwright build architecture         # build/architecture.docx

# Everything in techwright.yml, and a list of every failure at the end instead of the first one
techwright build --keep-going
```

To convert a single file without `techwright.yml`:

```bash
techwright docx docs/guide/02_design.md -o build/design.docx --template templates/sensor.docx
techwright slides docs/guide/02_design.md -o build/design.pptx --template templates/sensor.pptx --split-level 2
```

A file with `[[IF:]]` lines (`00_overview.md`, `03_operations.md`, the deck) needs its conditions, which only `techwright build` sets, so build those as documents.

## Templates

The Word template is pandoc's reference document, so its styles decide how everything looks. The file is built by `templates/make_templates.py`, which is the easiest place to see what a good template contains: the callout styles (`Div.note` to `Div.caution`), `Caption`, `Source Code`, headings, a title page with placeholders, and the `[[INSERTCONTENT]]` line.

```bash
techwright template check templates/sensor.docx --strict
techwright template check templates/sensor.pptx --strict
techwright template check templates/datasheet.docx --strict --prefix "@@" --marker "<<BODY>>"
techwright template show templates/sensor.docx
techwright template diff templates/sensor.docx templates/sensor_Draft.docx
techwright template usage word/design_review.docx
```

The placeholders the title page can use are `Replace-with-Title`, `-Author`, `-Version`, `-Document-Number`, `-Date`, `-Description` and `-Classification`. They are filled from the front matter of the first source, in the body, tables, headers and footers.

## Features by format

Every feature each format supports appears at least once in these files.

| Format | Features and where to see them |
|---|---|
| Word | Title page placeholders, status template, header and footer fields, contents list (`toc`, `toc_depth`), numbered captions, every callout style, heading levels 1 to 4, block quotes, footnotes, maths as Word equations, landscape and portrait sections, page breaks (`[[PAGEBREAK]]`), diagrams and pictures at a share of the text width (`width="100%"`, `{width=40%}`), captions above or below a diagram, `[[STYLE:]]`, document properties (subject, category, keywords), own placeholder prefix and body marker (`datasheet.docx`), file name patterns. See `docs/guide/` and `docs/datasheet.md` |
| PowerPoint | Title, section, one-column and two-column layouts (text and text, text and picture), nested bullets, incremental lists, speaker notes in both spellings, footer pattern, version shape, Draft template, diagrams with captions, picture, table, maths, callouts, code, include, condition, empty-title slide from a page break. See `docs/deck/slides.md` |
| PDF | Contents list on or off, the built-in LaTeX template with title page fields, a custom `.tex` template (`report.tex`), captions, task lists, callouts, maths, footnotes, every diagram type. See `docs/guide/` and `docs/datasheet.md` |
| HTML | Stylesheet template, embedded pictures, captions, contents list, callouts |

## Lint

```bash
techwright lint docs                    # built-in rules, structure rules and C4 model rules
techwright lint docs --engine vale      # Vale with the bundled Techwright style
techwright lint docs --format csv > issues.csv   # or --format github
techwright lint --show-vale-config
techwright lint --check-engines
```

`lint.markdownlint` in `techwright.yml` is commented out, because markdownlint runs in the container. Uncomment it once Docker works, and `.markdownlint.yaml` is used.

## Import a Word file or a deck

`techwright import` turns a Word file or a PowerPoint deck into Markdown. Headings, lists, tables, bold and italic text, pictures and captions are kept, and a caption becomes a `[[CAPTION:Figure]]` or `[[CAPTION:Table]]` line. A deck also keeps its sections, columns, code, callouts and speaker notes.

```bash
techwright import word/design_review.docx -o imported
# writes imported/design_review.md and imported/design_review/ (pictures)
techwright docx imported/design_review.md        # builds it again: imported/design_review.docx

techwright build deck
techwright import build/deck.pptx -o imported    # imported/deck.md
techwright slides imported/deck.md -t templates/sensor.pptx   # the same slides again
```

Without `-o`, the Markdown is written next to the input. `--force` replaces an existing `.md` file, and `--no-defloat-images` leaves floating Word pictures out instead of placing them inline. The deck's one equation is not imported, and a warning says so.

## Web site

`site:` in `techwright.yml` publishes the guide, the datasheet and the architecture as a MkDocs site, from the same sources.

```bash
techwright site init        # site/mkdocs.yml and site/docs/index.md, once
techwright site build       # pages in site/docs/<document>/, the site in site/build
```

Each source file is a page, with its diagrams, callouts and captions. `site/mkdocs.yml` is yours to change: techwright writes only the pages and `site/techwright-nav.yml`, which `mkdocs.yml` takes in with `INHERIT`. Change `engine: mkdocs` to `engine: starlight` and use another `dir` for an Astro + Starlight site.

## Links between pages

The overview links to the other chapters with wiki links, such as `[[Requirements]]` and `[[Design#Sequence|sequence of a reading]]`. They become links to the chapters in every output. `techwright lint docs` reports a link to a page that is not there, or that more than one page could mean.

## In techwright web

`spaces:` in `techwright.yml` gives the project, its architecture and its guide roles in techwright web. Open the project in the web page as an account named in it, such as `bob`, to see what each role may do:

```bash
techwright web user add alice --admin --root ..   # the workspace is the folder that holds this one
techwright web user add bob --root ..
techwright web --root .. --default-role reader
```

`bob` may change `architecture/` and only read the rest. The [techwright web](../docs/user/reference/web.md) chapter of the user guide covers accounts, spaces and roles.

## A space with a blueprint

`docs/userdocs` is a space with the Diátaxis blueprint (`blueprint: diataxis` under `spaces:`). Its pages are
tutorials, how-to guides, reference and explanation, each with a `type` and a `topic` in its front matter.
`techwright lint docs` checks their front matter and headings, `techwright build` writes `docs/userdocs/coverage.md`,
a grid of topics by type with the gaps marked, and **New page of type…** in techwright web makes a page from a
template. Its index ends with a query: a table of the pages still to finish, kept up to date by the build.

`docs/requirements` has the requirements blueprint: a page for each requirement (`FR-001`, `QR-001`, `CR-001`) with
its status, priority and arc42 chapter, and `[[c4:buffer]]`-style links to the elements of
`architecture/workspace.dsl` that meet it. `techwright generate` writes `docs/requirements/traceability.md`, which
lists each requirement with its references and the tests that name it (`tests/buffer.feature` names FR-001), and
the space's index queries the requirements not yet verified.

`docs/arc42` is the sensor node's architecture with the arc42 blueprint: the twelve chapters, decision records in
`decisions/`, a glossary in `glossary.yml`, and a C4 model in `model/workspace.dsl`. The model is a copy of
`architecture/workspace.dsl`, so the space stands on its own, and a test keeps the two the same. `techwright
generate` writes the context, building-block and deployment views, the decision index and the glossary into
`generated/`, which the chapters include, and `coverage.md`, which says which chapters are written. The views need
Docker, because structurizr-cli reads the DSL.

`docs/notes` is a personal space with the PARA blueprint: Alice's projects (with `status:`, `due:` and tasks),
areas, resources, and a finished project in `archive/`. Its index queries the open projects and their tasks.

The [Blueprints](../docs/user/reference/blueprints.md) chapter of the user guide covers each blueprint, and
Johnny.Decimal too.

`docs/procedures` is under full document control (`control: controlled`). Each procedure has a number from
`doc-numbers.yml`, an owner, approvers, a status, a version and a review date, which lint checks. `techwright
register docs/procedures` lists them and checks the register, and `techwright generate` writes
`docs/procedures/register.md`. In a clone of your own, `techwright approve docs/procedures/replace-battery.md
--dry-run` shows the version it would get, and `techwright release` freezes an approved version as PDF and HTML.
The `revision-history` generator writes `docs/procedures/replace-battery-history.md` from the release tags.
The [Document control](../docs/user/reference/document-control.md) chapter covers it.

## Structurizr and C4

```bash
techwright c4 check architecture/workspace.json
techwright c4 export architecture/workspace.json -o c4-out -f markdown   # c4-out/markdown/*.md, no Docker
techwright c4 export architecture/workspace.dsl -o c4-out -f png svg mermaid  # needs Docker
techwright c4 lock                                  # pins the Structurizr Local image
techwright c4 up architecture/workspace.dsl         # view and arrange the views in your browser; Ctrl+C stops it
techwright c4 up architecture/workspace.dsl --detach   # or leave it running ...
techwright c4 down                                  # ... and stop it later
techwright c4 diff architecture/workspace.dsl --from HEAD~1 --format markdown   # what changed in the model
```

`c4 up` opens `http://localhost:8080/workspace/1/diagrams`. Changes to `workspace.dsl` show when the page is reloaded. Layouts arranged in the diagram editor are saved to `workspace.json` beside it, and builds use them. The views here use `autoLayout`, so remove it from a view to arrange that view by hand.

Structurizr Local only answers requests for `localhost`, so the browser that draws the pictures shares Local's network. Pictures are drawn with Structurizr Local (`structurizr/structurizr local`, which replaces Structurizr Lite). The first picture pulls the image, which can take a while. `diagrams: {engine: source, format: plantuml}` in `techwright.yml` is the other route: `structurizr-cli` writes PlantUML text from `architecture/workspace.dsl`, and it is drawn like any other diagram. Both routes need Docker. Without it, `techwright c4 export architecture/workspace.json -f markdown` still writes the model as Markdown pages.

> **Note:** Generated pages and the export cache live in `.techwright/` at the project root. It is ignored by Git.

## Try the features

- **Variables and conditions:** `techwright build guide -f docx --var version=2.0 --condition internal=true`, then open the file. The `{{version}}` text, the file name and the internal-only paragraphs change.
- **Status templates:** the guide says `status: Draft`, so its Word file has a red "DRAFT" header. Change the status to `Released` in `docs/guide/00_overview.md` and the base template is used.
- **Templates:** the front matter in `docs/guide/00_overview.md` fills the `Replace-with-*` placeholders on the title page. The body goes where `[[INSERTCONTENT]]` stands.
- **Callouts, captions, page breaks, orientation, styles:** see `docs/guide/00_overview.md`, `docs/guide/02_design.md` and `docs/guide/03_operations.md` (`[[PAGEBREAK]]`). `[[STYLE:Lead Paragraph]]` applies a style the template defines.
- **Diagrams:** `docs/guide/02_design.md` has Graphviz, Mermaid and PlantUML blocks and a code include, with a full-width diagram (`width="100%"`) and one captioned below. `docs/guide/05_diagram_types.md` has the rest.
- **File names:** the guide is `guide-v1.0.docx` (`name: "{name}-v{version}"`) and the datasheet is `datasheet-1_0.docx` (`{version_safe}`). `techwright build release-notes` takes its version from `git describe --tags --always` (`version: git`), so it needs a commit in this folder's repository.
- **Your own template:** edit `templates/make_templates.py` and run `python templates/make_templates.py`, or point `outputs.docx.template` in `techwright.yml` at your own file and run `techwright template check YOUR.docx --strict`.
- **Your own documents:** add Markdown files to `docs/`, list them under a new entry in `documents:` in `techwright.yml`, and run `techwright build NAME`.

## If something fails

- Exit status `2` means the environment: Docker is not running or the image is not built. Run `techwright doctor`.
- Exit status `1` means a tool ran and failed. Its output is shown above the error.
- A diagram error names the file, the line and the tool's own message. `techwright build --keep-going` lists every failing diagram together.
- If Structurizr Local does not answer, check that Docker is running and that port 8080 is free (`c4.port` in `techwright.yml` changes it), then run `techwright c4 down` and try again.
- `techwright lint docs --strict` should report nothing for these files. If you change them, it names the file and line.
- Generated pages and caches live in `.techwright/` at the project root. It is ignored by Git and safe to delete.
