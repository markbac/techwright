---
title: "The Python API and troubleshooting"
type: reference
topic: documents
status: Draft
owner: markbac
review_due: 2027-06-30
---

# The Python API and troubleshooting

## Help

`techwright --help` lists the commands, and `techwright COMMAND --help` describes one, with examples. `techwright help`, `techwright help COMMAND` and `techwright COMMAND help` do the same.

## Legacy build files

Legacy `createdocs` build files, `techwright build --legacy`, `techwright new`, the document number register and `techwright migrate` are described in [Legacy build files](legacy.md).

## Python API

```python
from pathlib import Path
from techwright import DocxConverter, SlidesConverter, render_diagram
from techwright.convert import DeckConverter
from techwright.config import load_config
from techwright.build import build_document
from techwright.lint import DocLinter

DocxConverter(template_path=Path("Template.docx")).convert_file(Path("a.md"), Path("out/a.docx"))
SlidesConverter(split_level=1).convert_file(Path("a.md"), Path("out/a.pptx"))
DeckConverter(theme="dark", pdf=True).convert_file(Path("a.md"), Path("out/a.html"))  # an HTML deck, and its PDF

render_diagram("flowchart LR\n  A --> B", kind="mermaid").save("out/flow.svg")  # or .png, .webp or .pdf

config = load_config(Path("techwright.yml"))
build_document(config, config.documents["c4-guide"])

for issue in DocLinter().lint_path("docs").issues:
    print(issue)
```

`render_diagram` is described in [Diagrams and blocks as image files](writing.md#from-python). Failures raise `techwright.ConversionError` (unreadable or unsupported input, bad template, unwritable output) or `FileNotFoundError` (missing input or template). The library only uses the standard `logging` module and never configures it. The command line tools configure it with [ctxlogkit](https://github.com/markbac/py-logkit): progress on stderr, colour on a terminal only.

## Exit statuses

| Status | Meaning |
|---|---|
| `0` | Done, or only info and (without `--strict`) warnings reported |
| `1` | A document, file, diagram, generator or tool failed, or the configuration is wrong. Or an output exists and was not replaced, lint or `check` found an error (or a warning with `--strict`), or `diff --exit-code` found a change |
| `2` | The environment: no Docker, no image, or an unsupported platform. Or a file that is not Word or PowerPoint, a lint, `stats` or `diff` target that is missing or unreadable, or a Git command that failed |

## Old names

The commands `py-doc2docx`, `py-doc2slides`, `py-doclint` and `py-c4-exporter` still work and print a one-line note naming their replacement. `-q` hides the note. The old import names `pydoc2docx`, `pydoc2slides` and `pydoclint` also still work.

## Troubleshooting

- **Exit status `2`** means the environment: Docker is not running or the image is not built. Run `techwright doctor`.
- **Exit status `1`** means a tool ran and failed. Its whole output is shown above the error.
- **A diagram error** names the file, the line and the tool's own message. `techwright build --keep-going` lists every failing diagram together.
- **Structurizr Local does not answer**: check that Docker is running and that port 8080 is free (`c4.port` changes it), then run `techwright c4 down` and try again.
- **A question that takes no answer** on Windows (nothing you type shows, and Enter and Ctrl+C do nothing): an earlier program left the console raw. `techwright new` and `techwright init` now reset it before they ask. In an older version, close the tab, or give every answer as an option with `-y`.
- **Caches**: generated pages and exports live in `.techwright/` at the project root, and pictures in your user cache folder. Both are safe to delete.

## Running the tests

```bash
python -m pytest
ruff check .
```

The tests run pandoc, Graphviz and XeLaTeX on the host in place of the container when they are installed, and skip what they cannot run. The poster page tests run the page script in Chromium through Playwright: in `TECHWRIGHT_CHROMIUM` when it names one, else Playwright's own, else an installed Chrome.

Without a browser they are skipped, unless `TECHWRIGHT_BROWSER_TESTS=1`, as in CI, makes that a failure. CI runs on Linux and Windows with Python 3.14, the newest supported. Python 3.10, the oldest supported, is not tested in CI. macOS is not supported.
