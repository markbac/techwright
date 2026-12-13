"""The GitHub Actions callers ``techwright init --workflows`` writes into a docs repository.

Each caller is a few lines that call one of techwright's reusable workflows (``.github/workflows/docs-*.yml`` of
markbac/techwright) at its moving major tag, such as ``@v0``. In a source repository, with docs in spaces beside the
code, there is a check caller for each space, path-filtered to the space's folder, so changes to the code do not run
the docs checks and changes to the docs do not run the code's CI. ``.github/dependabot.yml`` keeps the actions of
the callers up to date. A file that is there already is kept.
"""

from __future__ import annotations

import logging
from pathlib import Path

from . import __version__
from .config import CONFIG_NAMES, ConfigError, load_config

logger = logging.getLogger(__name__)

REPOSITORY = "markbac/techwright"
FOLDER = Path(".github") / "workflows"


def major_ref() -> str:
    return f"v{__version__.split('.')[0]}"


def _uses(name: str) -> str:
    return f"{REPOSITORY}/.github/workflows/{name}.yml@{major_ref()}"


def _paths(folders: list[str]) -> str:
    entries = [f'      - "{f}/**"' for f in folders] + ['      - "techwright.yml"', '      - "doc-numbers.yml"']
    return "    paths:\n" + "\n".join(entries) + "\n"


def check_caller(space: str | None, folder: str | None) -> str:
    title = f"Docs check ({space})" if space else "Docs check"
    paths = _paths([folder]) if folder else ""
    space_input = f"    with:\n      space: {space}\n" if space else ""
    return f"""name: {title}

# techwright's checks on pull requests: check, lint (to code scanning) and the section changes as a comment.
on:
  pull_request:
{paths}  workflow_dispatch:

permissions:
  contents: read
  pull-requests: write
  security-events: write

jobs:
  docs:
    uses: {_uses("docs-check")}
{space_input}"""


def site_caller() -> str:
    return f"""name: Docs site

# The site of the docs, built and published to GitHub Pages on every push to the default branch.
on:
  push:
    branches: [main]
  workflow_dispatch:

permissions:
  contents: read
  pages: write
  id-token: write

concurrency:
  group: pages
  cancel-in-progress: false

jobs:
  docs:
    uses: {_uses("docs-site")}
"""


def release_caller() -> str:
    return f"""name: Docs release

# An approved version of a document (a tag <document_number>/vX.Y.Z, made by techwright's Approve): its frozen
# files, with checksums, on a GitHub Release.
on:
  push:
    tags: ["*/v*"]

permissions:
  contents: write

jobs:
  docs:
    uses: {_uses("docs-release")}
"""


def review_due_caller() -> str:
    return f"""name: Docs review due

# Once a week: one issue listing the documents due for review.
on:
  schedule:
    - cron: "23 6 * * 1"
  workflow_dispatch:

permissions:
  contents: read
  issues: write

jobs:
  docs:
    uses: {_uses("docs-review-due")}
"""


DEPENDABOT = """version: 2
# Keeps the actions of the workflows up to date. The docs workflows are called at techwright's major tag (v0),
# which moves with every release; a caller pinned to a full version, such as @v0.2.0, is moved on here.
updates:
  - package-ecosystem: github-actions
    directory: /
    schedule:
      interval: weekly
"""


def caller_files(folder: Path) -> dict[str, str]:
    """The callers for the project in ``folder``, by path below it."""
    folder = Path(folder).resolve()
    config = None
    for name in CONFIG_NAMES:
        if (folder / name).is_file():
            try:
                config = load_config(folder / name)
            except ConfigError as exc:
                logger.warning("%s does not load, so every space is checked as one: %s", name, exc)
            break
    files: dict[str, str] = {}
    spaces = {} if config is None else {
        name: space.path.resolve().relative_to(folder).as_posix() for name, space in config.spaces.items()
    }  # fmt: skip
    source = bool(spaces) and "." not in spaces.values()
    if source:
        for name, path in sorted(spaces.items()):
            files[(FOLDER / f"docs-check-{name}.yml").as_posix()] = check_caller(name, path)
    else:
        files[(FOLDER / "docs-check.yml").as_posix()] = check_caller(None, None)
    if config is not None and config.site is not None:
        files[(FOLDER / "docs-site.yml").as_posix()] = site_caller()
    files[(FOLDER / "docs-release.yml").as_posix()] = release_caller()
    files[(FOLDER / "docs-review-due.yml").as_posix()] = review_due_caller()
    files[".github/dependabot.yml"] = DEPENDABOT
    return files


def write_workflows(folder: Path) -> list[Path]:
    """Write the callers that are not there yet. Returns those written."""
    written = []
    for name, text in caller_files(folder).items():
        path = Path(folder) / name
        if path.exists():
            logger.warning("Kept %s: it is already there", path)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")
        written.append(path)
    return written
