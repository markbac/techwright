"""The live preview of a Structurizr workspace in techwright web: every view drawn, with a view picker.

structurizr-cli writes each view as PlantUML, and the page is built as any document preview is, so it takes
seconds rather than the minute Structurizr Local needs to start. A workspace that does not read raises an error
that names the file and line, and the preview keeps its last good drawing beside it.
"""

from __future__ import annotations

import json
import tempfile
from collections.abc import Callable
from pathlib import Path

from techwright.errors import ConversionError, ToolFailed

from .dsl import syntax_problem
from .model import load_workspace
from .structurizr import StructurizrCli, find_workspaces, includes, is_workspace, workspace_json

# Added to the preview page: shows one view at a time, chosen in a list at the top. The choice is told to the
# explorer by message and comes back in the address (#view=key), so it survives the page being built again.
PICKER = """<style>.c4-bar{position:sticky;top:0;z-index:9;background:#fff;border-bottom:1px solid #ddd;
padding:.4em .8em;font:14px sans-serif;display:flex;gap:.6em;align-items:center}
.c4-bar select{font:inherit}.c4-hidden{display:none!important}</style>
<script>(function(){
var views=[].slice.call(document.querySelectorAll('.c4-view'));if(!views.length)return;
var bar=document.createElement('div');bar.className='c4-bar';
var label=document.createElement('label');label.textContent='View ';var pick=document.createElement('select');
var all=document.createElement('option');all.value='';all.textContent='All views ('+views.length+')';pick.appendChild(all);
views.forEach(function(v){var o=document.createElement('option');o.value=v.dataset.key;
o.textContent=v.dataset.title;pick.appendChild(o);});label.appendChild(pick);bar.appendChild(label);
document.body.insertBefore(bar,document.body.firstChild);
function show(key){views.forEach(function(v){v.classList.toggle('c4-hidden',!!key&&v.dataset.key!==key);});}
var m=/[#&]view=([^&]*)/.exec(location.hash);var start=m?decodeURIComponent(m[1]):'';
if(views.some(function(v){return v.dataset.key===start;})){pick.value=start;show(start);}
pick.addEventListener('change',function(){show(pick.value);window.scrollTo(0,0);
parent.postMessage({techwrightView:pick.value},'*');});})();</script>"""


def workspace_for(file: Path, root: Path) -> Path:
    """The workspace to draw for ``file``: the file itself, or the workspace below ``root`` that includes it."""
    file = Path(file).resolve()
    if is_workspace(file):
        return file
    for candidate in find_workspaces(root):
        if candidate.suffix == ".dsl" and file in includes(candidate):
            return candidate
    raise ConversionError(f"{file.name} is not a workspace, and no workspace in the project includes it")


def _escape(text: str) -> str:
    """Text for a pandoc attribute value in double quotes, which pandoc escapes for HTML itself."""
    return text.replace("\\", "/").replace('"', "'").replace("\n", " ")


def markdown(ws, sources: dict[str, str], name: str) -> str:
    """The preview's Markdown: each view in a div of its own (key and title for the picker), with its PlantUML."""
    lines = ["---", f"title: {json.dumps(ws.name)}", "---", "", f"<!-- the views of {name} -->", ""]
    for view in ws.views:
        text = sources.get(view.key)
        if text is None:
            continue
        lines += [
            f'::: {{.c4-view data-key="{_escape(view.key)}" data-title="{_escape(view.heading)} ({view.kind})"}}',
            f"## {view.heading}",
            "",
        ]
        if view.description:
            lines += [view.description, ""]
        lines += ["```plantuml", text.strip(), "```", "", ":::", ""]
    if len(lines) == 6:
        lines += [f"{ws.name} has no views to draw yet. Add one under `views {{ }}`.", ""]
    return "\n".join(lines)


def read_views(workspace: Path, root: Path, runtime: Callable, cli_name: str | None):
    """The model of ``workspace``, and the PlantUML of each of its views by the view's key."""
    cache = root / ".techwright" / "c4"
    try:
        ws = load_workspace(workspace_json(workspace, cache / "json", runtime, cli_name))
        sources: dict[str, str] = {}
        if workspace.suffix == ".dsl":
            with tempfile.TemporaryDirectory(prefix="techwright-c4-preview-") as tmp:
                for made in StructurizrCli(runtime, cli_name).export(workspace, "plantuml", Path(tmp)):
                    if made.name.startswith("structurizr-") and made.suffix == ".puml":
                        sources[made.stem.removeprefix("structurizr-")] = made.read_text(encoding="utf-8")
    except ToolFailed as exc:
        problem = syntax_problem(str(exc), workspace, includes(workspace) if workspace.suffix == ".dsl" else [])
        if problem:
            raise ConversionError(f"Error: {problem.file.name} line {problem.line}: {problem.message}") from None
        raise
    return ws, sources


def build(source: Path, output: Path, runtime: Callable, convert: Callable[[Path, Path], Path]) -> Path:
    """Write the preview page of ``source`` to ``output``. ``convert(markdown, html)`` builds a document preview."""
    from techwright.config import ConfigError, find_config, load_config

    config = find_config(source.parent)
    project = None
    if config is not None:
        try:
            project = load_config(config)
        except ConfigError:
            project = None
    root = project.root if project else source.parent
    cli_name = project.c4.cli if project else None
    workspace = workspace_for(source, root)
    ws, sources = read_views(workspace, root, runtime, cli_name)
    with tempfile.TemporaryDirectory(prefix="techwright-c4-preview-") as tmp:
        page = Path(tmp) / f"{workspace.stem}.md"
        page.write_text(markdown(ws, sources, workspace.name), encoding="utf-8")
        convert(page, output)
    html = output.read_text(encoding="utf-8", errors="replace")
    html = html.replace("</body>", PICKER + "</body>", 1) if "</body>" in html else html + PICKER
    output.write_text(html, encoding="utf-8")
    return output
