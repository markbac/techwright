/* techwright web's diagrams page: choose or make a diagram, write it on the left, see it drawn on the right. */
"use strict";

const $ = (id) => document.getElementById(id);
const el = (tag, attrs = {}, ...children) => {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value != null && value !== false) node.setAttribute(key, value);
  }
  node.append(...children.flat(Infinity).filter((c) => c != null));
  return node;
};
const store = {
  get(key, fallback) { try { return JSON.parse(localStorage.getItem("techwright.diagrams." + key)) ?? fallback; } catch { return fallback; } },
  set(key, value) { try { localStorage.setItem("techwright.diagrams." + key, JSON.stringify(value)); } catch { /* private window */ } },
};
const address = (path, view) => "/diagrams?" + new URLSearchParams(view ? { path, view: 1 } : { path });

async function call(method, url, body) {
  const response = await fetch(url, { method, headers: body ? { "Content-Type": "application/json" } : {}, body: body && JSON.stringify(body) });
  if (response.status === 401) { location.href = "/login?" + new URLSearchParams({ next: location.pathname + location.search }); throw new Error("Sign in first"); }
  if (!response.ok) throw new Error((await response.json().catch(() => ({}))).error || response.statusText);
  return response;
}
const api = async (method, url, body) => (await call(method, url, body)).json();

function toast(message, error = false) {
  $("toast").textContent = message;
  $("toast").className = "toast" + (error ? " error" : "");
  $("toast").hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => ($("toast").hidden = true), error ? 6000 : 2800);
}
const fail = (error) => toast(error.message || String(error), true);

let types = [], files = [];
const typeOf = (kind) => types.find((t) => t.kind === kind);

// --- the list, and the gallery to start from ---------------------------------------------------------------------

function showFiles() {
  const words = $("filter").value.toLowerCase().split(/\s+/).filter(Boolean);
  const shown = files.filter((f) => words.every((w) => `${f.path} ${typeOf(f.kind).title}`.toLowerCase().includes(w)));
  const projects = new Map();
  for (const file of shown) {
    const [project, ...rest] = file.path.split("/");
    if (!projects.has(project)) projects.set(project, []);
    projects.get(project).push(el("a", { href: address(file.path) }, rest.join("/"), el("span", { class: "d-type" }, typeOf(file.kind).title)));
  }
  $("files").replaceChildren(shown.length
    ? el("div", { class: "d-files" }, [...projects].map(([name, links]) => [el("h2", {}, name), ...links]))
    : el("p", { class: "muted" }, files.length ? "No diagram matches." : "No diagrams yet. Choose a type below to start one."));
}

function showGallery() {
  $("gallery").replaceChildren(...types.map((type) => {
    const text = () => el("pre", {}, type.template.split("\n").slice(0, 10).join("\n"));  // when it cannot be drawn
    const picture = type.kind === "structurizr" ? text()
      : el("img", { src: "/api/diagrams/example/" + type.kind, alt: "", loading: "lazy", onerror: (e) => e.target.replaceWith(text()) });
    return el("button", { class: "card", onclick: () => askNew(type.kind) }, el("span", { class: "d-picture" }, picture),
      el("span", { class: "card-title" }, type.title), el("span", { class: "card-text" }, type.summary));
  }));
}

// --- a new diagram -------------------------------------------------------------------------------------------------

async function askNew(kind) {
  const projects = (await api("GET", "/api/projects")).map((p) => p.name);
  const names = projects.length ? projects : ["diagrams"];  // the first diagram of an empty workspace makes its project
  $("new-project").replaceChildren(...names.map((name) => el("option", { value: name }, name)));
  const last = current ? current.path.split("/")[0] : store.get("project", names[0]);
  $("new-project").value = names.includes(last) ? last : names[0];
  $("new-folder").value = current ? current.path.split("/").slice(1, -1).join("/") : "";
  $("new-kind").value = kind || (current && current.kind) || types[0].kind;
  $("new-name").value = "";
  $("new-error").textContent = "";
  $("new-form").dataset.first = projects.length ? "" : "1";
  describe();
  $("new-dialog").showModal();
  $("new-name").focus();
}
function describe() { $("new-summary").textContent = typeOf($("new-kind").value).summary; }

async function makeNew(event) {
  event.preventDefault();
  const project = $("new-project").value, folder = $("new-folder").value.trim().replace(/^\/+|\/+$/g, "");
  try {
    if ($("new-form").dataset.first) { await api("POST", "/api/projects", { name: project }); $("new-form").dataset.first = ""; }
    const made = await api("POST", "/api/diagrams/new", { folder: folder ? `${project}/${folder}` : project, name: $("new-name").value, kind: $("new-kind").value });
    store.set("project", project);
    location.href = address(made.path);
  } catch (error) { $("new-error").textContent = error.message; }
}

// --- the drawing: zoom, pan, fit, and over the whole window -------------------------------------------------------

const stage = $("stage"), image = $("drawing");
const at = { scale: 1, x: 0, y: 0, moved: false };  // moved: the reader chose a place, so a redraw keeps it

function place() {
  image.style.transform = `translate(${at.x}px, ${at.y}px) scale(${at.scale})`;
  $("level").textContent = Math.round(at.scale * 100) + "%";
}
function fit() {
  const w = image.naturalWidth || 800, h = image.naturalHeight || 600, box = stage.getBoundingClientRect();
  at.scale = Math.max(0.02, Math.min((box.width - 40) / w, (box.height - 40) / h, 2));
  at.x = (box.width - w * at.scale) / 2; at.y = (box.height - h * at.scale) / 2; at.moved = false;
  place();
}
function zoom(factor, cx = stage.clientWidth / 2, cy = stage.clientHeight / 2) {
  const next = Math.min(20, Math.max(0.05, at.scale * factor));
  at.x = cx - ((cx - at.x) * next) / at.scale; at.y = cy - ((cy - at.y) * next) / at.scale;
  at.scale = next; at.moved = true;
  place();
}
function setFull(on) {
  document.querySelector(".d-view").classList.toggle("full", on);
  $("full").setAttribute("aria-pressed", on);
  $("full").textContent = on ? "Close (Esc)" : "Full window";
  fit();
}
const isFull = () => document.querySelector(".d-view").classList.contains("full");

const fingers = new Map();
let drag = null, pinch = null;
const spread = () => { const [a, b] = [...fingers.values()]; return Math.hypot(a.x - b.x, a.y - b.y); };
stage.addEventListener("wheel", (e) => {
  e.preventDefault();
  const box = stage.getBoundingClientRect();
  zoom(e.deltaY < 0 ? 1.15 : 1 / 1.15, e.clientX - box.left, e.clientY - box.top);
}, { passive: false });
stage.addEventListener("pointerdown", (e) => {
  fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
  stage.setPointerCapture(e.pointerId);
  if (fingers.size === 2) { pinch = spread(); drag = null; return; }
  drag = { x: e.clientX - at.x, y: e.clientY - at.y };
  stage.classList.add("dragging");
});
stage.addEventListener("pointermove", (e) => {
  if (!fingers.has(e.pointerId)) return;
  fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
  if (pinch && fingers.size === 2) {
    const [a, b] = [...fingers.values()], box = stage.getBoundingClientRect(), now = spread();
    zoom(now / pinch, (a.x + b.x) / 2 - box.left, (a.y + b.y) / 2 - box.top);
    pinch = now;
  } else if (drag) { at.x = e.clientX - drag.x; at.y = e.clientY - drag.y; at.moved = true; place(); }
});
for (const name of ["pointerup", "pointercancel"]) stage.addEventListener(name, (e) => {
  fingers.delete(e.pointerId); pinch = null; drag = null; stage.classList.remove("dragging");
});
stage.addEventListener("dblclick", fit);
new ResizeObserver(() => { if (!at.moved && !image.hidden) fit(); }).observe(stage);

/** An SVG as a picture of its natural size: some tools give only a viewBox, which a browser draws at 300 x 150. */
function sized(svg) {
  const doc = new DOMParser().parseFromString(svg, "image/svg+xml"), root = doc.documentElement;
  const box = (root.getAttribute("viewBox") || "").split(/[\s,]+/).map(Number);
  if (root.nodeName !== "svg" || box.length !== 4 || (/^[\d.]+(px|pt)?$/.test(root.getAttribute("width") || "") && root.getAttribute("height"))) return svg;
  root.setAttribute("width", box[2]); root.setAttribute("height", box[3]);
  return new XMLSerializer().serializeToString(doc);
}

function showPicture(drawn) {
  const url = drawn.svg ? URL.createObjectURL(new Blob([sized(drawn.svg)], { type: "image/svg+xml" })) : "data:image/png;base64," + drawn.png;
  const before = image.src;
  image.onload = () => { image.hidden = false; if (!at.moved) fit(); if (before.startsWith("blob:")) URL.revokeObjectURL(before); };
  image.src = url;  // a picture: nothing in it runs
}

// --- the open diagram ----------------------------------------------------------------------------------------------

let current = null;  // { path, kind, edit, viewing, doc, live, dirty, modified, view }
let editor = null;
const follows = () => current.viewing || current.kind === "structurizr";  // drawn from the saved file, not the editor
const body = (more = {}) => ({ path: current.path, view: current.view, ...(follows() ? {} : { text: editor.getValue() }), ...more });

let drawing = false, again = false, timer = null;
/** Draw what is there now. One drawing at a time: changes made meanwhile are drawn together, after it. */
async function draw() {
  if (drawing) { again = true; return; }
  drawing = true;
  $("busy").textContent = "Drawing…";
  try {
    const sent = body();
    const checking = current.viewing ? { issues: [] } : api("POST", "/api/diagrams/check", sent);
    const drawn = await api("POST", "/api/diagrams/draw", sent);
    const { issues } = await checking;
    if (drawn.error == null) showPicture(drawn);
    stage.classList.toggle("stale", drawn.error != null);  // the last good drawing, faded
    showViews(drawn.views);
    showProblems(issues.some((i) => i.severity === "error") ? issues : [...drawn.issues, ...issues], drawn.error);
  } catch (error) { showProblems([], error.message); }
  $("busy").textContent = "";
  drawing = false;
  if (again) { again = false; draw(); }
}

function showProblems(issues, error) {
  if (!current.viewing) editor.setIssues(issues);
  $("problems").hidden = !issues.length && error == null;
  $("problems").classList.toggle("wrong", error != null || issues.some((i) => i.severity === "error"));
  $("problems").replaceChildren(...(issues.length
    ? issues.map((i) => el("button", { class: i.severity, onclick: () => { if (!current.viewing) editor.jumpTo(i.line); } },
      `Line ${i.line}: ${i.message}${i.suggestion ? " " + i.suggestion : ""}${/^[A-Z]+\d+$/.test(i.rule) ? ` (${i.rule})` : ""}`))
    : [el("p", { class: "error" }, error || "")]));
}

function showViews(views) {
  if (!views.length) return;
  $("view").hidden = false;
  $("view").replaceChildren(...views.map((v) => el("option", { value: v.key }, v.title)));
  current.view = $("view").value = views.find((v) => v.shown).key;
}

function saveState(text, error = false) {
  $("save-state").textContent = text;
  $("save-state").className = "save-state" + (error ? " error" : current.live ? " live" : "");
}

let saveTimer = null;
async function save() {
  clearTimeout(saveTimer);
  if (current.live || !current.dirty) return;  // a live document is saved by the server
  const text = editor.getValue();
  try {
    await api("PUT", "/api/file", { path: current.path, text });
    current.dirty = editor.getValue() !== text;
    saveState(current.dirty ? "Unsaved" : "Saved");
  } catch (error) { saveState("Not saved: " + error.message, true); }
}

/** A drawing of the saved file is drawn again when the file changes, by anyone. */
async function follow() {
  if (document.hidden) return;
  try {
    const { modified } = await api("GET", "/api/file?" + new URLSearchParams({ path: current.path }));
    if (current.modified !== modified) { current.modified = modified; draw(); }
  } catch { /* the next look tries again */ }
}

async function openEditor() {
  const { path } = current;
  editor = window.TechwrightEditor.create($("editor"), {
    issues: true,
    onSave: () => { if (current.live) toast("Saved as you type"); else save(); },
    onEdit: () => { if (follows()) return; clearTimeout(timer); timer = setTimeout(draw, 600); },
    onChange: () => { current.dirty = true; saveState("Unsaved"); clearTimeout(saveTimer); saveTimer = setTimeout(save, 900); },
  });
  const [file, me] = await Promise.all([api("GET", "/api/file?" + new URLSearchParams({ path })), api("GET", "/api/me")]);
  let doc = null;
  try {
    doc = await editor.newLiveDoc(path, { name: me.name, id: me.login },
      (others) => { if (current.live) saveState(others.length ? "Live, with " + others.join(", ") : "Live"); }, () => location.reload());
    current.live = true;
    saveState("Live");
    $("save-state").title = "Everyone with this diagram open edits it together; it is saved as you type";
  } catch (error) { toast(error.message + ": editing without others", true); }
  editor.swapDoc(doc || editor.newDoc(file.text, path));
  editor.focus();
}

async function download(format) {
  const button = $("png"), label = button.textContent;
  button.disabled = true; button.textContent = "Making it…";
  try {
    const response = await call("POST", "/api/diagrams/export", body({ format }));
    const name = decodeURIComponent(/filename\*=UTF-8''(\S+)/.exec(response.headers.get("content-disposition"))[1]);
    const url = URL.createObjectURL(await response.blob());
    el("a", { href: url, download: name }).click();
    setTimeout(() => URL.revokeObjectURL(url), 10000);
  } catch (error) { fail(error); }
  button.disabled = false; button.textContent = label;
}

function setHelp(open) {
  $("help").hidden = !open;
  $("help-toggle").setAttribute("aria-pressed", open);
  store.set("help", open);
}

async function openDiagram(path, viewing) {
  const known = files.find((f) => f.path === path);
  if (!known) throw new Error(`${path} is not a diagram you can open. It may have been moved or deleted.`);
  current = { ...known, viewing: viewing || !known.edit, live: false, dirty: false, view: null };
  const type = typeOf(current.kind);
  document.title = `${path.split("/").pop()} · techwright`;
  $("work").hidden = false;
  $("path").textContent = $("path").title = path;
  $("type").textContent = type.title;
  $("help").innerHTML = `<h1></h1>${type.help}`;  // the server's own pages, with any HTML in them as text
  $("help").firstChild.textContent = type.title;
  setHelp(!current.viewing && store.get("help", true));
  $("edit").hidden = current.viewing;
  document.querySelector(".d-panes").classList.toggle("viewing", current.viewing);
  $("mode").hidden = !known.edit;
  $("mode").textContent = current.viewing ? "Edit" : "View only";
  const labels = { svg: "SVG picture", bpmn: "BPMN 2.0 (.bpmn)", excalidraw: "Excalidraw scene", source: "Source text" };
  $("export").replaceChildren(el("option", { value: "" }, "Other formats"),
    ...type.formats.filter((f) => f !== "png").map((f) => el("option", { value: f }, labels[f])));
  image.alt = `${path.split("/").pop()}, drawn`;
  if (!current.viewing) await openEditor();
  if (follows()) { await follow(); setInterval(follow, 3000); } else draw();
}

// --- the page --------------------------------------------------------------------------------------------------------

$("new").onclick = () => askNew().catch(fail);
$("new-kind").onchange = describe;
$("new-cancel").onclick = () => $("new-dialog").close();
$("new-form").onsubmit = makeNew;
$("filter").oninput = showFiles;
$("in").onclick = () => zoom(1.25);
$("out").onclick = () => zoom(1 / 1.25);
$("fit").onclick = fit;
$("actual").onclick = () => zoom(1 / at.scale);
$("full").onclick = () => setFull(!isFull());
$("view").onchange = () => { current.view = $("view").value; at.moved = false; draw(); };
$("help-toggle").onclick = () => setHelp($("help").hidden);
$("mode").onclick = async () => { if (!current.viewing) await save(); location.href = address(current.path, !current.viewing); };
$("copy-link").onclick = async () => {
  const link = location.origin + address(current.path, true);
  try { await navigator.clipboard.writeText(link); toast("Copied the link"); }
  catch { prompt("The link to this diagram", link); }  // no clipboard on a plain http address
};
$("png").onclick = () => download("png");
$("export").onchange = (e) => { if (e.target.value) download(e.target.value); e.target.value = ""; };
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && isFull()) return setFull(false);
  if (!current || e.ctrlKey || e.metaKey || e.altKey || e.target.closest(".cm-editor, input, select, dialog")) return;
  const run = { "+": () => zoom(1.25), "=": () => zoom(1.25), "-": () => zoom(1 / 1.25), 0: fit, 1: () => zoom(1 / at.scale), f: () => setFull(!isFull()) }[e.key];
  if (run) { e.preventDefault(); run(); }
});
addEventListener("beforeunload", (e) => { if (current && current.dirty) e.preventDefault(); });

(async () => {
  [types, files] = await Promise.all([api("GET", "/api/diagrams/types"), api("GET", "/api/diagrams")]);
  $("new-kind").replaceChildren(...types.map((t) => el("option", { value: t.kind }, t.title)));
  const asked = new URLSearchParams(location.search), path = asked.get("path");
  if (path) {
    try { return await openDiagram(path, asked.has("view")); } catch (error) { $("work").hidden = true; current = null; fail(error); }
  }
  $("home").hidden = false;
  showFiles();
  showGallery();
})().catch(fail);
