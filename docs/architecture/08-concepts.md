---
title: "8 Cross-cutting concepts"
control: none
---

# 8 Cross-cutting concepts

The ideas that run through more than one part of techwright. They are where the tools run, what a space is, how
edits become commits, and how document control and releases are kept in Git.

## The tool runtime

### The tool image

The files in `src/techwright/runtime/definition` define the image:

| File | Holds |
|---|---|
| `Dockerfile` | The image, on Debian 12 |
| `requirements.txt` | The Python diagram tools and MkDocs |
| `package.json` | Mermaid, markdownlint, WaveDrom, bytefield-svg, Vega and Puppeteer, and for API documentation Redocly CLI, Widdershins, the AsyncAPI generator and its Markdown and HTML templates |
| `asyncapi-docs.js` | Runs the AsyncAPI generator with the installed templates, so it needs no network |
| `tools.lock` | Downloads with their SHA-256: pandoc, PlantUML, ditaa, Vale, `structurizr-cli`, Node.js, and the source of bpmn-text and arch-text, each at a pinned commit |
| `fetch.sh` | Downloads one of them and checks it |
| `export-diagrams.js` | Draws Structurizr views in Chromium |

`requirements.txt` also has schemdraw and python-chess, and `package.json` abcjs, for the `circuit`, `chess` and `music` fences. bpmn-text, for the `bpmnt` fence, has no release on npm, so the image builds its command line from that source, as bpmn-text's own `Dockerfile` does. It draws with the image's Chromium (`BPMN_TEXT_CHROMIUM`) rather than a browser of Playwright's own. arch-text, for the `archt` fence, is built the same way, as its own `Dockerfile` builds it: the compiler, the export page with Excalidraw's fonts, and the package a release attaches. It compiles a fence to an Excalidraw scene and exports the scene with the same Chromium (`ARCH_TEXT_CHROMIUM`), with no network.

The tag is a hash of the folder (`runtime/image.py`). A change to any of these files builds a new image, and a release that changes none of them reuses the old one. When the image with that tag is not on the machine, `image.ensure()` first pulls it from a registry, `ghcr.io/markbac` unless `runtime.image` or `TECHWRIGHT_IMAGE_REGISTRY` names another. The `tools.yml` workflow publishes both images there by tag. Only when the registry does not have it, or cannot be reached, is it built. Setting the registry to `none` always builds. Node.js comes from nodejs.org rather than Debian, whose version is too old for the current Vega, markdownlint and Astro packages. The AsyncAPI generator needs Node.js 24.

### The science image

`src/techwright/runtime/science` defines a second, optional image, `techwright-science`: the tool image (its `Dockerfile` starts `FROM` the tool image's tag) with the scientific Python libraries of its `requirements.txt`, such as RDKit, matplotlib, CoolProp and pvlib. Its tag is a hash of its folder and of the tool image's definition (`image.science_ref()`). A renderer with `image="science"` runs in it: `diagrams/render.py` asks `image.ensure_science()` for its tag, which pulls it or builds it when it is not there, and passes it to `Runtime.run(image=...)`. The diagram cache keys such a picture by the science image's tag. `techwright tools build --science` builds it ahead of time.

It is a second image, not part of the first. A project that draws none of these fences never downloads their few hundred MB of libraries.

### Running a tool

`runtime/engine.py` starts every program in a fresh container:

- as the calling user (`--user uid:gid`), so files it writes belong to the user;
- with `--cap-drop ALL`, `no-new-privileges` and no network unless the step asks (the Astro site build and Vale package downloads do);
- with only the folders the step needs mounted, read-only unless the step writes there, at the same path inside the container, so error messages name real paths;
- with a shared volume for caches that live inside the container (fonts, TeX, Chromium profiles, npm).

Arguments are a list, never a shell string. A path in the arguments must lie under a mount, so a tool cannot be pointed at a file it was not given. A tool that fails raises an error with its whole output. A timeout kills the container.

### Windows and WSL

On Windows, Docker Engine runs in a WSL 2 distribution, and every engine command goes through `wsl.exe -d <distro> --exec`. Paths are translated with `wslpath`. WSL stops a distribution soon after its last `wsl.exe` exits, and Docker and its containers with it. Short steps are not affected, because each runs through `wsl.exe` until it ends. A container that must outlive the command that started it, such as Structurizr Local for `techwright c4 up`, is kept alive by `Runtime.keep_alive()`: a `sleep` in the distro that ends when Local stops. A detached Local records that process in `.techwright/c4-keepalive.pid`, and `techwright c4 down` ends it after checking that the number still belongs to `wsl.exe`.

### Structurizr Local

`c4/stack.py` starts Structurizr Local on a private Docker network. The tool container joins Local's network namespace, because Local answers only requests for `localhost`. Two modes share the code:

| Mode | Folder Local reads | Settings | Used by |
|---|---|---|---|
| Drawing | A temporary copy of the workspace folder, with the named workspace as the only `workspace.*`, and its `workspace.json` layouts when the workspace is a `.dsl` | Not editable, no auto-save | `techwright build`, `c4 export`, `site` |
| Live | The project folder | Editable, auto-save | `techwright c4 up` |

Drawing works on a copy because Local writes `workspace.json` whenever it reads a DSL, and prefers a `.dsl` when both files are there. Given the project folder, it once drew the DSL in place of the JSON a document named and wrote over the hand-written JSON. Live editing needs the project folder, because the layouts arranged in the browser must be saved where the project keeps them.

## Spaces

A space is one or more folders with roles, a blueprint and a level of document control of their own. A project
folder in the workspace is a space. Its `techwright.yml` can name folders of it as spaces too, under `spaces:`. A
source repository keeps its docs this way, beside the code. Roles, lowest first, are reader, author, reviewer,
approver and admin. See [[c4:techwright.web.people]].

## Git is the store

The files and their history are the record: the server's database holds only people, roles and notifications. A
live document is kept in memory and written to its file; the file stays the source. History is never rewritten.
A change is a worktree on its own branch, merged by squashing. See [[c4:techwright.web.saver]].

## Blueprints and lint

A blueprint configures what techwright already does. Its page types are templates, its rules are lint rules, and
its views are generators. A space without one works the same, without the checks. See [[c4:techwright.cli.linter]].

## Document control in tags

A level for each folder says what lint checks: nothing, an owner and status, or a number, approvers and a review
date. An approved version is an annotated tag. Its trailers say who approved it, for which page and which code
version. The revision history, the releases and the library are read back from the tags.
