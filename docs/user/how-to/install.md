---
title: "Installation"
type: how-to
topic: documents
status: Draft
owner: markbac
review_due: 2027-06-30
---

# Installation

## Before you start

- Linux, or Windows 11 with WSL 2 (`wsl --install -d Ubuntu`).
- Python 3.10 or later, and Git.

## Steps

1. Install the Python package, in a virtual environment of its own (see [Python package](#python-package)).
1. Install Docker Engine with `techwright setup`, unless Docker already works.
1. Get the tool image: the first command that needs it pulls it, or run `techwright tools pull` now (see [Tool container](#tool-container)).
1. Run `techwright doctor`, which checks each part and says what to fix.

### Python package

techwright needs Python 3.10 or later. Install it in a virtual environment of its own, so its packages and those of other programs cannot conflict. On Windows, `scripts/update.ps1` makes one in `.venv` (see [Keeping up to date](#keeping-up-to-date)):

```powershell
git clone https://github.com/markbac/techwright.git
cd techwright
.\scripts\update.ps1   # .venv, techwright in it, the tool image, and techwright first on your PATH
```

By hand, on any platform:

```bash
git clone https://github.com/markbac/techwright.git
cd techwright
python -m venv .venv
.venv/bin/pip install -e .            # Windows: .venv\Scripts\pip; ctxlogkit is installed from GitHub with it
.venv/bin/pip install -e ".[dev]"     # with pytest, ruff, build and twine
```

### Supported platforms

Linux and Windows. The tool runner refuses to start on any other platform, with exit status `2` and a message that names the two supported ones. Commands that run no external tool work wherever Python does: `lint` with the built-in rules, `template`, `import` of Word and PowerPoint files without vector pictures, and `c4 check` and `c4 export -f markdown` on a `workspace.json`.

### Tool container

Programs that are not Python run inside one container image, so nothing but Python and Docker has to be installed. They include pandoc, TeX, PlantUML, Mermaid, Graphviz, Chromium, `structurizr-cli`, Vale, markdownlint, MkDocs and Node. On Linux that is Docker. On Windows it is Docker Engine inside a WSL 2 distribution, not Docker Desktop.

```bash
techwright setup             # install Docker Engine (Ubuntu or Debian: in the WSL distro on Windows, or here on Linux)
techwright tools build       # build the image here (several GB, 5 to 30 minutes the first time, with progress)
techwright doctor            # check the platform, WSL, Docker, the image, a trivial run, a BPMN drawing and an architecture drawing
techwright tools status      # image tag, and the version of each tool inside it
techwright tools prune       # remove images left by older techwright versions
techwright tools lock        # only after changing a tool version in tools.lock
```

On Windows, WSL stops a distribution seconds after its last command ends, and Docker stops with it. Starting both again takes several seconds. So while techwright runs, it keeps the distribution running with a `cat` process. That process ends when techwright does, however techwright ends. A preview, `--watch` and `techwright web` then build in under a second after a pause, not in five. The first build after WSL was stopped still waits for it to start.

`techwright setup` shows the steps it will run as root and asks first. `--yes` skips the question and `--dry-run` prints the script and runs nothing. `--distro NAME` sets up that WSL distribution instead of `runtime.wsl_distro` or the default one. It adds Docker's apt repository, installs the engine, adds your user to the `docker` group, turns on systemd in the distro and starts Docker. WSL itself must already be installed (`wsl --install -d Ubuntu`). It does nothing when Docker already works, and a build never runs it. After it, run `wsl --shutdown` once on Windows so the new group takes effect.

The image is built from a `Dockerfile` that ships in the package, and its tag is a hash of that folder. A release that changes the toolchain builds a new image, and one that does not reuses the old one. A command that needs the image and finds none pulls it from the GitHub Container Registry, by the same hash. It builds the image only when the registry does not have it (see [The tool image](../reference/workflows.md#the-tool-image)). Downloads that are not Debian packages (pandoc, PlantUML, ditaa, Vale, structurizr-cli and Node.js) are listed in `tools.lock` with their checksums, and a mismatch stops the build. Builds behind a proxy that re-signs TLS take `--ca-file`. `techwright tools build --no-cache` builds every layer again, for example to pick up Debian security updates. Machines that cannot build can use `techwright tools save` and `techwright tools load`.

`techwright.yml` can name the engine:

```yaml
runtime:
  docker: /usr/bin/docker   # if it is not on the path
  wsl_distro: Ubuntu        # Windows only: the distribution that runs Docker
```

> [!NOTE]
> WSL stops a distribution soon after its last `wsl.exe` process ends, and Docker and its containers with it. techwright keeps one running for as long as a long-lived container needs it, such as Structurizr Local during `techwright c4 up`.

#### The science image

The scientific fences, `molecule`, `phylogeny`, `ternary`, `seq-logo`, `upset`, `smith`, `plasmid`, `gene-locus`, `cie`, `sun-path` and `thermo-cycle`, are drawn in a second image, `techwright-science`. It is the tool image with RDKit, matplotlib, CoolProp and the other libraries they need, a few hundred MB more. It is optional. techwright builds it the first time a document or poster uses one of those fences, which takes a few minutes. A project that uses none never downloads it. To build it ahead of time, such as on a machine that will be offline:

```bash
techwright tools build --science
```

Its tag is a hash of its own definition and of the tool image's, so it is built again when either changes.

### Keeping up to date

After a pull, a change of dependencies or the tool image takes effect only after a reinstall and a rebuild. On Windows, `scripts/update.ps1` does every step and checks each one, stopping at the first that fails with what to do about it:

```powershell
.\scripts\update.ps1              # pull, reinstall, rebuild the image if it changed, techwright doctor
.\scripts\update.ps1 -Dev -Test   # also the test tools, the test suite and the documentation lint
```

| Step | What it does |
|---|---|
| Code | `git pull --ff-only`, which never merges over your own commits. When the pull changes the script itself, the new version runs at once, with the same options. `-NoPull` skips it |
| Python | techwright's own virtual environment, `.venv` in the repository, made from Python 3.10 or later when it is missing or broken. `-RecreateVenv` makes it again; `-System` uses the Python on the `PATH` and `-Python` another one instead |
| Packages | `pip install -e .[web]` (with `-Dev`, `.[dev]`) and `pip check`, so a new dependency is installed. In `.venv`, `pip check` sees only techwright's packages |
| Command | `techwright` starts, and the `techwright` on the `PATH` is this one. Its folder, `.venv\Scripts`, is put first on your user `PATH` when it is not already, so a new terminal runs it; `-NoPath` leaves the `PATH` alone. An older install found first is named, with the command that removes it |
| VS Code | When VS Code is installed, techwright's [extension](../../../editors/vscode/README.md) is built and installed into it. It is installed again when its version or any of its files changed, and left alone otherwise. Building it needs Node.js. A failure here is reported, and the update goes on. `-NoVSCode` skips the step, and `-Code` names VS Code's `code.cmd` when it is not on the `PATH` |
| Wave | When [Wave Terminal](../reference/projects.md#wave-terminal) is installed, techwright's preview widget is added to its sidebar, and updated when it changed. Your other widgets are kept, and a `widgets.json` that cannot be read is left alone. It also checks that `wsh` is there. A failure here is reported, and the update goes on. `-NoWave` skips the step |
| Docker | The container engine answers. `techwright setup` installs it when it does not |
| Tool image | Built when its definition changed, every layer again with `-Rebuild`, and older images removed unless `-KeepOldImages`. `-CaFile` passes a proxy's certificate to the build |
| Doctor | `techwright doctor` |
| Tests | With `-Test`, the test suite and `techwright lint docs --strict` |

`scripts/install-vscode-extension.ps1` does the VS Code step on its own, and `-Force` installs the extension even when it is up to date. `scripts/install-wave-widget.ps1` does the Wave step on its own.

If Windows refuses to run the script, run it once with `powershell -ExecutionPolicy Bypass -File scripts\update.ps1`, or allow local scripts with `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`. On Linux the same steps are `git pull`, `pip install -e .`, `techwright tools build` and `techwright doctor`.

### Exit statuses

Environment problems (no engine, no image, an unsupported platform) exit with status `2`. A tool that runs and fails exits with `1`, and its whole output is shown.

### Upgrading from the native renderers

Earlier versions drew Word and PowerPoint files themselves unless a document said `engine: pandoc`. That path is removed, so Docker is needed for every conversion.

- `engine` in `techwright.yml` is an error, with a message. Delete it.
- `keep_template_body`, `keep_template_slides`, `title_layout` and `content_layout` are errors too, and so are `--keep-template-body`, `--keep-template-slides`, `--title-layout` and `--content-layout`. The document now goes where the template has `[[INSERTCONTENT]]` (at the end without one), and pandoc picks the layouts.
- Output looks different: pandoc's styles replace the old ones. Check your templates, and run `techwright doctor` first.
- `DocxConverter` and `SlidesConverter` keep their names. They take an optional `runtime` and connect to the container on first use.
