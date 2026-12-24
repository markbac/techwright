"""The diagrams page (/diagrams): make, edit, view and export one diagram file at a time, of every kind techwright draws.

The drawing is techwright's own (diagram_api), in the tool container and its cache, so a file looks here as it
does in a document. The help, the template and the suffix of each type are in ``diagram_types/<type>.md``: its first
fence is the template.

A person who may only read sees the saved file drawn. Text that is not saved yet is taken only from people who may
write there: PlantUML's ``!include`` reads the files beside the diagram, which could be in a space the reader has no
role in.
"""

from __future__ import annotations

import base64
import functools
import os
import re
import tempfile
import threading
from importlib import resources
from pathlib import Path, PurePosixPath
from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, Response
from markdown_it import MarkdownIt
from pydantic import BaseModel

from ..c4.preview import read_views, workspace_for
from ..c4.structurizr import includes
from ..diagram_api import Picture, render_diagram
from ..diagram_cli import EXTENSIONS
from ..diagrams.render import _FRONT, with_mermaid_config, workers
from ..errors import ConversionError, EnvironmentProblem, ToolFailed
from ..hub.roles import rank
from ..lint import archt, bpmn
from ..runtime import Mount
from .c4 import _project, runtime_for
from .people import People
from .workspace import HIDDEN, Workspace, WorkspaceError

ORDER = ("bpmnt", "archt", "mermaid", "plantuml", "dot", "structurizr", "wavedrom", "vega-lite", "vega", "ditaa",
         "bytefield-svg", "pikchr", "railroad")  # fmt: skip
SUFFIXES = {**EXTENSIONS, ".iuml": "plantuml", ".dsl": "structurizr"}
CHECKS = {"bpmnt": bpmn.check, "archt": archt.check}  # the tools with a check of their own
# A type's other export: the suffix, the media type, and the command that writes it
COMPILED = {
    "bpmnt": ("bpmn", "application/xml", lambda src, out: ["bpmn-text", "build", src, "-f", "bpmn", "-o", out]),
    "archt": ("excalidraw", "application/json", lambda src, out: ["arch-text", "build", src, "-o", out]),
}
LARGEST = 500_000  # characters
NAME = re.compile(r"^[^\\/:*?\"<>|\x00-\x1f.][^\\/:*?\"<>|\x00-\x1f]{0,79}$")
_FENCE = re.compile(r"^```(\S+)\n(.*?)^```$", re.MULTILINE | re.DOTALL)
_MD = MarkdownIt("commonmark", {"html": False}).enable("table")
# How the tools say where a mistake is: "line 3" of most, "at 2:16" of WaveDrom
_LINE = re.compile(r"\bline (\d+)|\bat (\d+):\d+")
_PIKCHR = re.compile(r"^/\*\s*(\d+) \*/", re.MULTILINE)
_NOISE = re.compile(r"^\s+at |^\s*File \"|^Traceback|^\s*\^|^Picked up |<pre>|</pre>|^/\*")
_MERMAID_COMMENT = re.compile(r"^\s*%%(?!\{)[^\n]+\n?", re.MULTILINE)


class DiagramBody(BaseModel):
    path: str
    text: str | None = None  # the text in the editor; none: the file as it is saved
    view: str | None = None  # the view of a Structurizr workspace


class ExportBody(DiagramBody):
    format: str


class NewBody(BaseModel):
    folder: str
    name: str
    kind: str


def kind_of(name: str) -> str | None:
    """The type of a diagram file by its suffix, or None for any other file."""
    name = name.lower()
    return next((SUFFIXES[s] for s in sorted(SUFFIXES, key=len, reverse=True) if name.endswith(s)), None)


@functools.cache
def types() -> list[dict]:
    """Every type the page makes: its title, suffix, template, and the help on its language as HTML."""
    folder = resources.files("techwright.web") / "diagram_types"
    found = []
    for kind in ORDER:
        _, front, body = folder.joinpath(f"{kind}.md").read_text(encoding="utf-8").split("---\n", 2)
        facts = dict(line.split(": ", 1) for line in front.splitlines())
        template = _FENCE.search(body)
        assert template and template[1] == kind, kind
        formats = ["svg", "png"] if kind != "ditaa" else ["png"]
        # The language first, then the template: it is in the editor already, until it is changed
        words = body.replace(template[0], "", 1) + f"\n## The example to start from\n\n{template[0]}\n"
        found.append({"kind": kind, **facts, "template": template[2], "help": _MD.render(words),
                      "formats": [*formats, *([COMPILED[kind][0]] if kind in COMPILED else []), "source"]})  # fmt: skip
    return found


def _mermaid_line(text: str, line: int) -> int:
    """The line of ``text`` that Mermaid calls ``line``: it counts after its front matter, comments and first blanks."""
    front = _FRONT.match(text)
    kept = range(front.end() if front else 0, len(text))
    gone = {i for m in _MERMAID_COMMENT.finditer(text, kept.start) for i in range(*m.span())}
    places = [i for i in kept if i not in gone]
    while places and text[places[0]].isspace():
        places.pop(0)
    breaks = [n for n, i in enumerate(places) if text[i] == "\n"]
    if not places or line - 2 >= len(breaks) or line < 1:
        return line
    at = places[0] if line == 1 else places[min(breaks[line - 2] + 1, len(places) - 1)]
    return text.count("\n", 0, at) + 1


def problem(kind: str, text: str, output: str) -> tuple[int | None, str]:
    """Where a tool's output says the mistake is, when it does, and what it says without its stack trace."""
    lines = [line.strip() for line in output.splitlines() if line.strip() and not _NOISE.search(line)]
    said = next((line for line in lines if re.search(r"error|exception", line, re.I)), lines[0] if lines else "")
    said = re.sub(r"^(\w+ \[Error\]|Error|ERROR|ValueError|SyntaxError):\s*", "", said) or "It could not be drawn"
    if kind == "pikchr":
        rows = _PIKCHR.findall(output)
        return (int(rows[-1]) if rows else None), said
    found = _LINE.search(said)
    if not found:
        return None, said
    line = int(found[1] or found[2])
    if kind == "mermaid":
        actual = _mermaid_line(text, line)
        said = said.replace(f"line {line}", f"line {actual}").rstrip(":")
        got = re.search(r"\bgot '([^']+)'", output)
        return actual, said + (f": {got[1]} is not expected here" if got else "")
    if kind == "structurizr":
        said = said.split(f"line {line}: ", 1)[-1]
    if kind == "plantuml":
        said = "PlantUML cannot read this line"
    return min(line, text.count("\n") + 1), said


def _compiled(kind: str, text: str, runtime) -> bytes:
    """The .bpmn or .excalidraw file of a diagram, for the editors that open one."""
    suffix, _, command = COMPILED[kind]
    with tempfile.TemporaryDirectory(prefix="techwright-diagram-") as folder:
        work = Path(folder)
        source, output = work / f"diagram.{kind}", work / f"diagram.{suffix}"
        source.write_text(text, encoding="utf-8", newline="\n")
        runtime().run(command(source, output), mounts=[Mount(work, writable=True)], workdir=work, timeout=300)
        return output.read_bytes()


class Models:
    """The views of the Structurizr workspaces drawn lately, read again when one of a workspace's files changes."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.seen: dict[Path, tuple] = {}

    def views(self, file: Path) -> list[dict]:
        project = _project(file)
        root = project.root if project else file.parent
        workspace = workspace_for(file, root)
        stamp = tuple((f, f.stat().st_mtime_ns) for f in [workspace, *includes(workspace)] if f.is_file())
        with self.lock:  # one at a time: each starts structurizr-cli twice
            known = self.seen.get(workspace)
            if known and known[0] == stamp:
                return known[1]
            ws, sources = read_views(workspace, root, runtime_for(file), project.c4.cli if project else None)
            views = [{"key": v.key, "title": f"{v.heading} ({v.kind})", "text": sources[v.key]}
                     for v in ws.views if v.key in sources]  # fmt: skip
            if len(self.seen) > 50:
                self.seen.clear()
            self.seen[workspace] = (stamp, views)
            return views


def install(app: FastAPI, people: People, workspace: Workspace, edited) -> None:
    """``edited(request, *files)`` records files changed on the page, to be committed."""
    static = resources.files("techwright.web") / "static"
    slots = threading.Semaphore(workers())  # each drawing is a container
    models = Models()

    def may_edit(request: Request, path: str) -> bool:
        return rank(people.role(request.state.user, path)[1]) >= rank("author")

    def opened(request: Request, body: DiagramBody) -> tuple[Path, str, str]:
        """The file, its type, and the text to draw: the editor's, or the file's."""
        people.need(request, body.path, "reader" if body.text is None else "author")
        file = workspace.resolve(body.path, must_exist=True)
        kind = kind_of(file.name)
        if kind is None:
            raise WorkspaceError(f"{file.name} is not a diagram")
        text = workspace.read_text(body.path) if body.text is None or kind == "structurizr" else body.text
        if len(text) > LARGEST:
            raise WorkspaceError(f"{file.name} is too long to draw here", 413)
        return file, kind, text

    def picture(file: Path, kind: str, text: str, view: str | None) -> tuple[Picture, list[dict]]:
        """What to draw, and the views to choose from when it is a Structurizr workspace."""
        if kind == "structurizr":
            views = models.views(file)
            if not views:
                raise ConversionError("The workspace has no views to draw yet. Add one under views { }")
            chosen = next((v for v in views if v["key"] == view), views[0])
            drawn = render_diagram(chosen["text"], "plantuml", base=file.parent, runtime=runtime_for(file))
            return drawn, [{"key": v["key"], "title": v["title"], "shown": v is chosen} for v in views]
        if kind == "mermaid":
            project = _project(file)
            text = with_mermaid_config(text, project.mermaid if project else None)
        return render_diagram(text, kind, base=file.parent, runtime=runtime_for(file)), []

    @app.get("/diagrams", response_class=HTMLResponse)
    def page():
        return HTMLResponse(static.joinpath("diagrams.html").read_text(encoding="utf-8"),
                            headers={"Cache-Control": "no-store"})  # fmt: skip

    @app.get("/api/diagrams/types")
    def diagram_types():
        return types()

    @app.get("/api/diagrams")
    def listed(request: Request):
        """Every diagram file the person may read, by project."""
        found = []
        for top in workspace.projects():
            for folder, dirs, files in os.walk(workspace.root / top["name"]):
                dirs[:] = sorted(d for d in dirs if d not in HIDDEN and d != ".techwright")
                for name in sorted(files):
                    kind, file = kind_of(name), Path(folder, name)
                    if kind is None or file.is_symlink():
                        continue
                    path = workspace.relative(file)
                    if people.readable(request.state.user, path):
                        found.append({"path": path, "kind": kind, "edit": may_edit(request, path)})
        return found

    @app.get("/api/diagrams/example/{kind}")
    def example(kind: str):
        """A type's template as a picture, for the gallery. It is drawn once, then comes from the diagram cache."""
        found = next((t for t in types() if t["kind"] == kind), None)
        if found is None or kind == "structurizr":  # a model is several pictures, and a file to read
            return Response(status_code=404)
        try:
            with slots, tempfile.TemporaryDirectory(prefix="techwright-example-") as empty:
                drawn = render_diagram(found["template"], kind, base=empty, runtime=runtime_for(workspace.root / "x"))
                data = drawn.to_svg().encode() if drawn.has_svg else drawn.to_png()
        except ConversionError:
            return Response(status_code=404)
        headers = {"Cache-Control": "max-age=3600", "Content-Security-Policy": "sandbox"}
        return Response(data, media_type="image/svg+xml" if drawn.has_svg else "image/png", headers=headers)

    @app.post("/api/diagrams/new")
    def new(body: NewBody, request: Request):
        """A new file from its type's template."""
        found = next((t for t in types() if t["kind"] == body.kind), None)
        if found is None:
            raise WorkspaceError(f"There is no diagram type {body.kind}")
        name = body.name.strip()
        if not NAME.match(name):
            raise WorkspaceError('Give the diagram a name without / \\ : * ? " < > |')
        if not name.lower().endswith(found["suffix"]):
            name += found["suffix"]
        path = (PurePosixPath(body.folder.strip("/")) / name).as_posix()
        people.need(request, path, "author")
        if workspace.resolve(path).exists():
            raise WorkspaceError(f"{path} already exists", 409)
        edited(request, workspace.write_text(path, found["template"]))
        return {"path": path}

    @app.post("/api/diagrams/draw")
    def draw(body: DiagramBody, request: Request):
        """The diagram as SVG (or a PNG, for a tool that writes no SVG), or what is wrong with it."""
        file, kind, text = opened(request, body)
        result: dict = {"svg": None, "png": None, "views": [], "error": None, "issues": []}
        try:
            with slots:
                drawn, result["views"] = picture(file, kind, text, body.view)
                if drawn.has_svg:
                    result["svg"] = drawn.to_svg()
                else:
                    result["png"] = base64.b64encode(drawn.to_png()).decode()
        except EnvironmentProblem as exc:  # not the diagram's fault: no Docker, or no tool image
            result["error"] = str(exc)
        except ConversionError as exc:
            line, said = problem(kind, text, exc.output if isinstance(exc, ToolFailed) else str(exc))
            result["error"] = said
            if line:
                result["issues"] = [{"line": line, "column": None, "severity": "error", "rule": kind, "message": said,
                                     "suggestion": None}]  # fmt: skip
        return result

    @app.post("/api/diagrams/check")
    def check(body: DiagramBody, request: Request):
        """What bpmn-text or arch-text finds in the diagram. The other tools say what is wrong when they draw."""
        file, kind, text = opened(request, body)
        if kind not in CHECKS:
            return {"issues": []}
        try:
            with slots:
                issues = CHECKS[kind]([(file, 0, text)], runtime_for(file)())
        except ConversionError:
            return {"issues": []}  # the drawing fails for the same reason, and says so
        return {"issues": [{"line": i.line, "column": i.column, "severity": i.severity, "rule": i.rule,
                            "message": i.message, "suggestion": i.suggestion} for i in issues]}  # fmt: skip

    @app.post("/api/diagrams/export")
    def export(body: ExportBody, request: Request):
        """The diagram as a file: a picture, its source, or what a BPMN modeller or Excalidraw opens."""
        file, kind, text = opened(request, body)
        stem = file.name[
            : -len(next(s for s in sorted(SUFFIXES, key=len, reverse=True) if file.name.lower().endswith(s)))
        ]
        if body.format not in next(t["formats"] for t in types() if t["kind"] == kind):
            raise WorkspaceError(f"A {kind} diagram has no {body.format} export")
        if body.format == "source":
            return _file(text.encode("utf-8"), file.name, "text/plain; charset=utf-8")
        try:
            with slots:
                if body.format in ("svg", "png"):
                    drawn, views = picture(file, kind, text, body.view)
                    if shown := next((v["key"] for v in views if v["shown"]), None):
                        stem += f"-{shown}"
                    if body.format == "svg":
                        return _file(drawn.to_svg().encode("utf-8"), f"{stem}.svg", "image/svg+xml")
                    return _file(drawn.to_png(), f"{stem}.png", "image/png")
                suffix, media, _ = COMPILED[kind]
                return _file(_compiled(kind, text, runtime_for(file)), f"{stem}.{suffix}", media)
        except EnvironmentProblem as exc:
            raise WorkspaceError(str(exc), 503) from None
        except ConversionError as exc:
            said = problem(kind, text, exc.output if isinstance(exc, ToolFailed) else str(exc))[1]
            raise WorkspaceError(f"It cannot be exported until it draws: {said}") from None


def _file(data: bytes, name: str, media: str) -> Response:
    plain = re.sub(r"[^A-Za-z0-9 ._-]", "_", name)
    return Response(data, media_type=media, headers={
        "Content-Disposition": f"attachment; filename=\"{plain}\"; filename*=UTF-8''{quote(name)}",
        "Cache-Control": "no-store"})  # fmt: skip
