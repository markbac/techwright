/* techwright web: the explorer, editor, live preview, jobs and lint report. No build step, no framework. */
"use strict";

const $ = (sel, root = document) => root.querySelector(sel);
const el = (tag, attrs = {}, ...children) => {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === "class") node.className = value;
    else if (key.startsWith("on")) node.addEventListener(key.slice(2), value);
    else if (value === true) node.setAttribute(key, "");
    else if (value !== false && value != null) node.setAttribute(key, value);
  }
  for (const child of children.flat()) if (child != null) node.append(child.nodeType ? child : String(child));
  return node;
};
const store = {
  get(key, fallback) { try { const v = localStorage.getItem("techwright." + key); return v == null ? fallback : JSON.parse(v); } catch { return fallback; } },
  set(key, value) { try { localStorage.setItem("techwright." + key, JSON.stringify(value)); } catch { /* private window */ } },
};
const parentOf = (path) => path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "";
const baseName = (path) => path.slice(path.lastIndexOf("/") + 1);
const projectOf = (path) => path.split("/")[0];
const isMarkdown = (path) => /\.(md|markdown)$/i.test(path);
const isModel = (path) => /\.dsl$/i.test(path);  // a Structurizr workspace, or a part of one it includes
const isImage = (path) => /\.(png|jpe?g|gif|webp|svg|bmp|ico)$/i.test(path);
// Files that are never text. Any other file opens in the editor, as source code, a log or a note; the server says
// when one is not text after all (it has a zero byte, as binaries do), and the page shows it as a file instead
const BINARY = /\.(png|jpe?g|gif|webp|bmp|ico|tiff?|pdf|docx?|dotx|xlsx?|xlsm|pptx?|potx|od[tspg]|rtf|zip|7z|gz|tgz|bz2|xz|rar|tar|jar|war|whl|egg|exe|dll|so|dylib|bin|o|obj|a|lib|pdb|class|pyc|pyd|wasm|woff2?|ttf|otf|eot|mp3|mp4|m4a|wav|ogg|flac|mov|avi|mkv|webm|sqlite3?|db|mdb|accdb|psd|ai|eps|vsdx?|msi|cab|iso|img|dmg|elf|hex|map|lnk)$/i;
const isText = (path) => !BINARY.test(path);
const isPdf = (path) => /\.pdf$/i.test(path);
const isWord = (path) => /\.docx$/i.test(path);
const urlPath = (path) => path.split("/").map(encodeURIComponent).join("/");

// --- server calls ----------------------------------------------------------------------------

async function api(method, url, body) {
  const options = { method, headers: {} };
  if (body instanceof FormData) options.body = body;
  else if (body !== undefined) { options.body = JSON.stringify(body); options.headers["Content-Type"] = "application/json"; }
  const response = await fetch(url, options);
  if (response.status === 401 && !url.startsWith("/auth/")) { location.href = "/login"; throw new Error("Sign in first"); }
  const kind = response.headers.get("content-type") || "";
  const data = kind.includes("json") ? await response.json() : await response.text();
  if (!response.ok) {
    const message = (data && (data.error || (Array.isArray(data.detail) ? data.detail.map((d) => d.msg).join("; ") : data.detail))) || response.statusText;
    throw new Error(message);
  }
  return data;
}
const q = (params) => "?" + new URLSearchParams(params).toString();

function toast(message, error = false) {
  const box = $("#toast");
  box.textContent = message;
  box.className = "toast" + (error ? " error" : "");
  box.hidden = false;
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => (box.hidden = true), error ? 6000 : 2800);
}
const fail = (error) => toast(error.message || String(error), true);

// --- dialogs ---------------------------------------------------------------------------------

function dialog(title, fields, okLabel = "OK") {
  return new Promise((resolve) => {
    const modal = $("#modal"), body = $("#modal-body");
    $("#modal-title").textContent = title;
    $("#modal-ok").textContent = okLabel;
    $("#modal-cancel").hidden = false;
    $("#modal-form").classList.remove("wide");
    body.replaceChildren();
    const inputs = {};
    for (const field of fields) {
      if (field.type === "check") {
        const input = el("input", { type: "checkbox", checked: !!field.value });
        inputs[field.name] = input;
        body.append(el("label", { class: "check" }, input, el("span", {}, field.title ? el("b", {}, field.title + ". ") : null, field.label)));
      } else if (field.type === "text-only") {
        body.append(el("p", field.label.includes("\n") ? { class: "lines" } : {}, field.label));
      } else if (field.type === "select") {
        const input = el("select", {}, ...field.options.map(([value, label]) => el("option", { value, selected: value === field.value }, label)));
        inputs[field.name] = input;
        body.append(el("label", {}, field.label), input);
      } else {
        const input = el("input", { type: field.type || "text", value: field.value || "", placeholder: field.placeholder || "",
          autocomplete: field.type === "password" ? "new-password" : "off" });
        inputs[field.name] = input;
        body.append(el("label", {}, field.label), input);
      }
    }
    const close = (result) => { modal.hidden = true; $("#modal-form").onsubmit = null; $("#modal-cancel").onclick = null; resolve(result); };
    $("#modal-form").onsubmit = (event) => {
      event.preventDefault();
      const result = {};
      for (const [name, input] of Object.entries(inputs)) result[name] = input.type === "checkbox" ? input.checked : input.type === "password" ? input.value : input.value.trim();
      close(result);
    };
    $("#modal-cancel").onclick = () => close(null);
    modal.hidden = false;
    const first = body.querySelector("input[type=text]");
    if (first) { first.focus(); const dot = first.value.lastIndexOf("."); first.setSelectionRange(0, dot > 0 ? dot : first.value.length); }
    else $("#modal-ok").focus();
  });
}
/** A dialog of content of its own, such as a list with buttons; ``fill(body, refill)`` builds it. */
function panel(title, fill) {
  return new Promise((resolve) => {
    const modal = $("#modal"), body = $("#modal-body");
    $("#modal-title").textContent = title;
    $("#modal-ok").textContent = "Close";
    $("#modal-cancel").hidden = true;
    $("#modal-form").classList.add("wide");
    const refill = () => Promise.resolve(fill(body, refill)).catch(fail);
    const close = () => { modal.hidden = true; $("#modal-cancel").hidden = false; $("#modal-form").onsubmit = null; resolve(); };
    $("#modal-form").onsubmit = (event) => { event.preventDefault(); close(); };
    $("#modal-cancel").onclick = close;
    body.replaceChildren();
    modal.hidden = false;  // shown before it is filled, so what it holds can take the focus
    refill();
  });
}
const ask = (title, label, value) => dialog(title, [{ name: "value", label, value }]).then((r) => r && r.value);
const confirmBox = (title, text, ok = "Delete") => dialog(title, [{ type: "text-only", label: text }], ok).then((r) => !!r);

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") { if (!$("#modal").hidden) $("#modal-cancel").click(); hideMenus(); }
});

// --- the explorer ----------------------------------------------------------------------------

const state = {
  projects: [], trees: {}, open: new Set(store.get("open", [])), selected: null,
  docs: new Map(), active: null, // open files: path -> { path, text, saved, editorDoc, modified }
  pages: new Map(), spaces: new Map(), // the wiki's pages (status chips) and the spaces of open projects (colours)
};

async function loadProjects() {
  state.projects = await api("GET", "/api/projects");
  await Promise.all([...state.projects.filter((p) => state.open.has(p.name)).map((p) => loadTree(p.name, false)), loadPages()]);
  renderTree();
}

/** The pages' status and version, and each open project's spaces, for the chips and colours of the tree. */
async function loadPages() {
  const [pages] = await Promise.all([api("GET", "/api/pages").catch(() => []),
    ...state.projects.filter((p) => state.open.has(p.name)).map((p) => loadSpaces(p.name))]);
  state.pages = new Map(pages.map((p) => [p.path, p]));
}
async function loadSpaces(project) {
  const found = await api("GET", "/api/overview" + q({ project })).catch(() => null);
  if (!found) return;
  for (const space of found.spaces) {
    if (space.folder === project && !space.blueprint) continue;
    state.spaces.set(space.folder, { ...space, colour: spaceColour(space.folder) });
  }
  state.overview = state.overview || {};
  state.overview[project] = found;
}

async function loadTree(project, render = true) {
  try { state.trees[project] = await api("GET", "/api/tree" + q({ path: project })); }
  catch (error) { delete state.trees[project]; }
  if (render) renderTree();
}

async function refreshProject(path) {
  const project = projectOf(path);
  if (!state.projects.some((p) => p.name === project)) return loadProjects();
  await loadTree(project);
}

function toggle(path) {
  if (state.open.has(path)) state.open.delete(path); else state.open.add(path);
  store.set("open", [...state.open]);
  if (!path.includes("/") && state.open.has(path) && !state.trees[path]) return loadSpaces(path).then(() => loadTree(path));
  renderTree();
}

function renderTree() {
  const tree = $("#tree");
  const scroll = tree.scrollTop;
  tree.replaceChildren();
  if (!state.projects.length) {
    tree.append(el("div", { class: "welcome" },
      el("p", {}, "No projects yet. Make one with ＋, or drop a folder here."),
      el("button", { onclick: () => addExamples().catch(fail) }, "📚 Add example projects")));
  }
  for (const project of state.projects) {
    const open = state.open.has(project.name);
    const name = project.change ? `${project.change.project} · ${project.change.title}` : project.name;
    tree.append(nodeRow({ name, path: project.name, type: "dir", change: project.change }, open, true, project.config && !project.change));
    if (open && state.trees[project.name]) tree.append(childList(state.trees[project.name].children));
  }
  tree.scrollTop = scroll;
}

function childList(children) {
  const box = el("div", { class: "children" });
  for (const child of children) {
    const open = state.open.has(child.path);
    box.append(nodeRow(child, open, false, false));
    if (child.type === "dir" && open) box.append(childList(child.children || []));
  }
  return box;
}

// One SVG icon set, drawn with the current colour; a file's kind gives the colour (app.css .k-*)
const ICONS = {
  page: "M4 1.5h5.5L13 5v9.5H4zM9.5 1.5V5H13M6 8h5M6 10.5h5",
  folder: "M1.5 3.5h4.5l1.5 1.5h7v8.5h-13z",
  open: "M1.5 3.5h4.5l1.5 1.5h6v2M1.5 13.5l2-6.5h12l-2 6.5z",
  project: "M2.5 2.5h4.5a2 2 0 0 1 1 .5 2 2 0 0 1 1-.5h4.5v10H9a1 1 0 0 0-1 1 1 1 0 0 0-1-1H2.5zM8 3v10.5",
  change: "M5 2.5v8M5 13.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3zM11 5.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3zM11 5.5c0 4-6 3-6 5",
  image: "M2 3h12v10H2zM2 11l3.5-3.5L8 10l2-2 4 4M10.5 6.5h.01",
  deck: "M1.5 2.5h13v8.5h-13zM8 11v3M5.5 14h5M4 8l2.5-2.5L8.5 7.5 12 4.5",
  poster: "M3 1.5h10v13H3zM5 4h6v4H5zM5 10h6M5 12h4",
  model: "M2 2.5h5v4H2zM9 9.5h5v4H9zM4.5 6.5v5.5H9M11.5 9.5V4.5H7",
  config: "M8 5.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5zM8 1.5v2M8 12.5v2M1.5 8h2M12.5 8h2M3.4 3.4l1.4 1.4M11.2 11.2l1.4 1.4M3.4 12.6l1.4-1.4M11.2 4.8l1.4-1.4",
  pdf: "M4 1.5h5.5L13 5v9.5H4zM9.5 1.5V5H13M5.5 11.5h5",
  word: "M4 1.5h5.5L13 5v9.5H4zM6 8l1 4 1-3 1 3 1-4",
  file: "M4 1.5h5.5L13 5v9.5H4zM9.5 1.5V5H13",
  tutorial: "M1.5 5.5 8 2.5l6.5 3L8 8.5zM4 7v3.5c2 1.5 6 1.5 8 0V7",
  howto: "M3 2.5h10v11H3zM5.5 5.5h5M5.5 8h5M5.5 10.5h3",
  reference: "M3 1.5h8.5l1.5 1.5v11.5H3zM5.5 5h5M5.5 7.5h5M5.5 10h5",
  explanation: "M8 1.5a4.5 4.5 0 0 0-2.5 8.2V11.5h5V9.7A4.5 4.5 0 0 0 8 1.5zM6 14h4",
  read: "M8 4c-1.5-1.2-3.5-1.5-6-1.5v10c2.5 0 4.5.3 6 1.5 1.5-1.2 3.5-1.5 6-1.5v-10c-2.5 0-4.5.3-6 1.5zM8 4v10",
  search: "M7 2.5a4.5 4.5 0 1 0 0 9 4.5 4.5 0 0 0 0-9zM10.3 10.3 14 14",
};
function svgIcon(name) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", "0 0 16 16"); svg.setAttribute("class", "svg-ico"); svg.setAttribute("aria-hidden", "true");
  const path = document.createElementNS("http://www.w3.org/2000/svg", "path");
  path.setAttribute("d", ICONS[name] || ICONS.file);
  path.setAttribute("fill", "none"); path.setAttribute("stroke", "currentColor"); path.setAttribute("stroke-width", "1.3");
  path.setAttribute("stroke-linecap", "round"); path.setAttribute("stroke-linejoin", "round");
  svg.append(path);
  return svg;
}
// A Diátaxis folder by its name, so a space's tutorials, how-to guides, reference and explanation stand out
const FOLDER_KINDS = { tutorials: "tutorial", "how-to": "howto", howto: "howto", reference: "reference", explanation: "explanation" };

function icon(node, project) {
  if (node.change) return "change";
  if (project) return "project";
  if (node.type === "dir") return FOLDER_KINDS[node.name.toLowerCase()] || (state.open.has(node.path) ? "open" : "folder");
  const path = node.path;
  if (isMarkdown(path)) return /slides|deck/i.test(baseName(path)) ? "deck" : /poster/i.test(path) ? "poster" : "page";
  if (isModel(path)) return "model";
  if (isImage(path)) return "image";
  if (/\.(docx|dotx)$/i.test(path)) return "word";
  if (/\.(pptx|potx)$/i.test(path)) return "deck";
  if (/\.pdf$/i.test(path)) return "pdf";
  if (/\.ya?ml$/i.test(path)) return "config";
  return "file";
}
const ICON_CLASS = { open: "folder", folder: "folder", howto: "howto" };

// A page's status as a chip: Draft, In review, Approved v1.0.0; nothing for a page without one
function statusChip(path) {
  const page = state.pages.get(path);
  if (!page || !page.status) return null;
  const s = page.status.toLowerCase();
  const kind = /approved|released|issued/.test(s) ? "approved" : /review/.test(s) ? "review" : /stub/.test(s) ? "stub" : "draft";
  const text = kind === "approved" && page.version ? `${page.status} v${page.version}` : kind === "review" ? "In review" : page.status;
  return el("span", { class: "chip " + kind, title: (page.number ? page.number + ": " : "") + page.title }, text);
}
// The colour of each space, from its folder: the same space has the same colour everywhere
const SPACE_COLOURS = ["#4f46e5", "#0d9488", "#db2777", "#ea580c", "#16a34a", "#7c3aed", "#0284c7", "#ca8a04"];
function spaceColour(folder) {
  let h = 0;
  for (const c of folder) h = (h * 31 + c.charCodeAt(0)) >>> 0;
  return SPACE_COLOURS[h % SPACE_COLOURS.length];
}

function nodeRow(node, open, project, config) {
  const doc = state.docs.get(node.path);
  const space = node.type === "dir" ? state.spaces.get(node.path) : null;
  const kind = icon(node, project);
  const info = project ? state.projects.find((p) => p.name === node.path) : null;
  const row = el("div", {
    class: "node" + (project ? " project" : "") + (space ? " space" : "") + (state.selected === node.path ? " selected" : "") + (doc && doc.dirty ? " dirty" : ""),
    draggable: project ? "false" : "true", "data-path": node.path, "data-type": node.type, title: node.path,
    style: space ? `--space: ${space.colour}` : null,
  },
    el("span", { class: "twist" }, node.type === "dir" ? (open ? "▾" : "▸") : ""),
    el("span", { class: "ico k-" + (ICON_CLASS[kind] || kind) }, svgIcon(kind)),
    el("span", { class: "name" }, node.name),
    space && space.blueprint ? el("span", { class: "bp", title: `A space with the ${space.blueprint.title} blueprint` }, space.blueprint.title) : null,
    node.type === "file" ? statusChip(node.path) : null,
    node.change ? el("span", { class: "chip branch", title: "A change: the branch " + node.change.branch }, "change") : null,
    info && info.branch && !node.change ? el("span", { class: "chip branch", title: (info.remote ? "On GitHub or another remote. " : "Only here: no remote. ") + "The branch " + info.branch }, (info.remote ? "⇅ " : "") + info.branch) : null,
    config ? el("span", { class: "tag", title: "Has a techwright.yml: builds as a whole" }, "yml") : null,
    el("span", { class: "more", title: "Actions", onclick: (e) => { e.stopPropagation(); contextMenu(e, node, project); } }, "⋯"),
  );
  row.addEventListener("click", () => {
    state.selected = node.path;
    if (node.type === "dir") toggle(node.path); else { openFile(node.path); renderTree(); }
  });
  row.addEventListener("contextmenu", (e) => { e.preventDefault(); state.selected = node.path; renderTree(); contextMenu(e, node, project); });
  row.addEventListener("dragstart", (e) => { e.dataTransfer.setData("application/x-techwright-path", node.path); e.dataTransfer.effectAllowed = "move"; });
  const target = node.type === "dir" ? node.path : parentOf(node.path);
  row.addEventListener("dragover", (e) => { e.preventDefault(); e.stopPropagation(); row.classList.add("drop"); e.dataTransfer.dropEffect = e.dataTransfer.types.includes("application/x-techwright-path") ? "move" : "copy"; });
  row.addEventListener("dragleave", () => row.classList.remove("drop"));
  row.addEventListener("drop", (e) => { e.preventDefault(); e.stopPropagation(); row.classList.remove("drop"); dropOn(e, target); });
  return row;
}

// The tree's empty space: a folder dropped there becomes a new project
const treeBox = $("#tree");
treeBox.addEventListener("dragover", (e) => { if (e.dataTransfer.types.includes("Files")) { e.preventDefault(); treeBox.classList.add("drop-root"); } });
treeBox.addEventListener("dragleave", (e) => { if (e.target === treeBox) treeBox.classList.remove("drop-root"); });
treeBox.addEventListener("drop", (e) => { e.preventDefault(); treeBox.classList.remove("drop-root"); dropOn(e, ""); });

async function dropOn(event, folder) {
  const moved = event.dataTransfer.getData("application/x-techwright-path");
  if (moved) {
    if (!folder) return toast("Drop it on a project or a folder");
    const target = folder + "/" + baseName(moved);
    if (target === moved || parentOf(moved) === folder) return;
    try { await api("POST", "/api/move", { source: moved, target }); retarget(moved, target); await refreshProject(target); if (projectOf(moved) !== projectOf(target)) await refreshProject(moved); toast(`Moved to ${folder}`); }
    catch (error) { fail(error); }
    return;
  }
  const files = await droppedFiles(event.dataTransfer);
  if (!files.length) return;
  if (!folder) {
    // On empty space: a single folder becomes a project of its name; loose files ask for one
    const tops = new Set(files.map((f) => f.path.split("/")[0]));
    const oneFolder = tops.size === 1 && files.every((f) => f.path.includes("/"));
    const name = await ask("New project", "Name of the project for these files", oneFolder ? [...tops][0] : "");
    if (!name) return;
    try { await api("POST", "/api/projects", { name }); } catch (error) { if (!/exists/.test(error.message)) return fail(error); }
    if (oneFolder) files.forEach((f) => (f.path = f.path.split("/").slice(1).join("/")));
    state.open.add(name); store.set("open", [...state.open]);
    await upload(name, files);
    return loadProjects();
  }
  await upload(folder, files);
}

async function droppedFiles(transfer) {
  const items = [...(transfer.items || [])].filter((item) => item.kind === "file");
  const entries = items.map((item) => item.webkitGetAsEntry && item.webkitGetAsEntry()).filter(Boolean);
  if (!entries.length) return [...transfer.files].map((file) => ({ file, path: file.name }));
  const found = [];
  const readAll = (reader) => new Promise((resolve, reject) => {
    const all = [];
    const next = () => reader.readEntries((batch) => { if (!batch.length) resolve(all); else { all.push(...batch); next(); } }, reject);
    next();
  });
  async function walk(entry, prefix) {
    if (entry.isFile) {
      const file = await new Promise((resolve, reject) => entry.file(resolve, reject));
      if (!/^(\.DS_Store|Thumbs\.db)$/.test(file.name)) found.push({ file, path: prefix + file.name });
    } else if (entry.isDirectory) {
      if ([".git", "node_modules", "__pycache__", ".venv"].includes(entry.name)) return;
      for (const child of await readAll(entry.createReader())) await walk(child, prefix + entry.name + "/");
    }
  }
  for (const entry of entries) await walk(entry, "");
  return found;
}

async function upload(folder, files, unzip = null) {
  if (unzip === null && files.length === 1 && /\.zip$/i.test(files[0].path)) {
    const choice = await dialog("Upload a zip", [
      { type: "text-only", label: `${files[0].path} will go into ${folder}.` },
      { type: "check", name: "unzip", label: "Unpack it (keep its folders)", value: true },
    ], "Upload");
    if (!choice) return;
    unzip = choice.unzip;
  }
  const bar = el("div", { class: "upload-bar" }, el("div", {}, `Uploading ${files.length} file(s) to ${folder}`), el("div", { class: "bar" }, el("div")));
  $("#sidebar").append(bar);
  const total = files.reduce((sum, f) => sum + f.file.size, 0) || 1;
  let sent = 0, written = 0;
  try {
    // In batches, so a big folder does not become one huge request
    for (let i = 0; i < files.length;) {
      const form = new FormData(), paths = [];
      let size = 0;
      form.append("folder", folder);
      while (i < files.length && (paths.length === 0 || (paths.length < 100 && size + files[i].file.size < 64e6))) {
        form.append("files", files[i].file, baseName(files[i].path));
        paths.push(files[i].path); size += files[i].file.size; i++;
      }
      form.append("paths", JSON.stringify(paths));
      form.append("unzip", unzip ? "true" : "false");
      const result = await api("POST", "/api/upload", form);
      written += result.written.length; sent += size;
      bar.querySelector(".bar div").style.width = Math.round((100 * sent) / total) + "%";
    }
    toast(`${written} file(s) added to ${folder}`);
    state.open.add(folder); store.set("open", [...state.open]);
    for (const doc of state.docs.values()) if (!doc.dirty) reloadIfChanged(doc);
  } catch (error) { fail(error); }
  finally { bar.remove(); await refreshProject(folder); }
}

function pickFiles(folder, directory = false) {
  const input = directory ? $("#folder-input") : $("#file-input");
  input.value = "";
  input.onchange = () => {
    const files = [...input.files].map((file) => ({ file, path: file.webkitRelativePath || file.name }));
    if (files.length) upload(folder, files);
  };
  input.click();
}

// --- menus -----------------------------------------------------------------------------------

function hideMenus() { for (const menu of document.querySelectorAll(".context, .menu")) menu.hidden = true; }
document.addEventListener("click", (e) => { if (!e.target.closest(".context, .menu, .menu-wrap > button")) hideMenus(); });

function showContext(event, items) {
  const menu = $("#context");
  menu.replaceChildren(...items.map((item) => {
    if (item === "-") return el("hr");
    if (item.label && !item.run) return el("div", { class: "label" }, item.label);
    return el("button", { class: item.danger ? "danger" : "", onclick: () => { hideMenus(); Promise.resolve(item.run()).catch(fail); } }, item.text);
  }));
  menu.hidden = false;
  const { innerWidth: w, innerHeight: h } = window;
  const box = menu.getBoundingClientRect();
  menu.style.left = Math.min(event.clientX, w - box.width - 8) + "px";
  menu.style.top = Math.min(event.clientY, h - box.height - 8) + "px";
}

async function contextMenu(event, node, project) {
  const path = node.path, dir = node.type === "dir";
  // The space's blueprint, for "New page of type" and "Archive"; a space without one gives {}
  const blueprint = await api("GET", "/api/blueprint" + q({ path })).catch(() => ({}));
  const folder = dir ? path : parentOf(path);
  const items = [];
  if (project) {
    const config = (state.projects.find((p) => p.name === path) || {}).config;
    if (config) {
      items.push({ label: "Build" },
        { text: "Build everything", run: () => build(path) },
        { text: "Build Word only", run: () => build(path, "docx") },
        { text: "Build PDF only", run: () => build(path, "pdf") },
        { text: "Build PowerPoint only", run: () => build(path, "pptx") },
        { text: "Build posters only", run: () => build(path, "poster") },
        { text: "Build with lint first", run: () => build(path, null, true) },
        { text: "Build the web site too", run: () => build(path, null, false, true) },
        { text: "Export as one PDF", run: () => exportPdf(path) },
        { text: "Check (no build)", run: () => runJob("/api/check", { path }) }, "-");
    }
    items.unshift({ text: "Project home", run: () => openHome(path) }, "-");
    items.push({ text: "Lint the project", run: () => lint(path) }, "-", { label: "Git" },
      node.change ? { text: "Close the change…", run: () => closeChange(path) } : { text: "Start a change…", run: () => startChange(path) },
      ...(node.change ? [{ text: "Request review…", run: () => requestReview(path) }] : []),
      { text: "Save with message…", run: () => checkpoint(path) });
    if (!node.change) items.push({ text: "Roles…", run: () => spaceRoles(path) });
    items.push("-");
  } else if (!dir && isMarkdown(path)) {
    items.push({ text: "Open", run: () => openFile(path) },
      { text: "Preview as document", run: () => openFile(path).then(() => setPreview("document")) },
      { text: "Preview as slides", run: () => openFile(path).then(() => setPreview("deck")) },
      { text: "Preview as poster", run: () => openFile(path).then(() => setPreview("poster")) }, "-",
      { label: "Convert to" },
      ...Object.entries(info.convert).map(([kind, label]) => ({ text: label, run: () => convert(path, kind) })), "-",
      { text: "Lint", run: () => lint(path) }, { text: "History", run: () => showHistory(path) },
      { text: "Approve…", run: () => approvePage(path) }, "-");
  } else if (!dir) {
    items.push({ text: "Open", run: () => openFile(path) }, { text: "History", run: () => showHistory(path) });
    if (/\.(html?|pdf|svg|png|jpe?g|gif|webp)$/i.test(path)) items.push({ text: "Open in a new tab", run: () => window.open("/raw/" + urlPath(path), "_blank") });
    items.push("-");
  } else {
    items.push({ text: "Lint this folder", run: () => lint(path) }, "-");
  }
  if (blueprint.types) {
    items.push({ text: `New page of type… (${blueprint.title})`, run: () => newTypedPage(path, blueprint) });
    const archived = blueprint.archive && (path === blueprint.archive || path.startsWith(blueprint.archive + "/"));
    if (blueprint.archive && !archived && path !== blueprint.space) items.push({ text: "Archive", run: () => archivePath(path) });
  } else if (dir && !path.includes("~")) {
    items.push({ text: "Use a blueprint…", run: () => useBlueprint(path) });
  }
  items.push(
    { text: "New file…", run: () => newFile(folder) },
    { text: "New folder…", run: () => newFolder(folder) },
    { text: "Upload files…", run: () => pickFiles(folder) },
    { text: "Upload a folder…", run: () => pickFiles(folder, true) }, "-",
    { text: dir ? "Download as zip" : "Download", run: () => (window.location.href = "/api/download" + q({ path })) },
    { text: "Rename…", run: () => rename(path) },
    { text: "Delete…", danger: true, run: () => remove(path, dir) },
  );
  showContext(event, items);
}

async function newProject() {
  const result = await dialog("New project", [
    { name: "name", label: "Folder name", placeholder: "pump-controller" },
    { name: "title", label: "Title (for techwright init)", placeholder: "Pump Controller" },
    { type: "check", name: "init", label: "Start it with techwright init (techwright.yml and a first document)", value: true },
    { type: "select", name: "blueprint", label: "Blueprint (with techwright init)", value: "",
      options: [["", "None"], ...(await blueprintChoices())] },
  ], "Create");
  if (!result || !result.name) return;
  const made = await api("POST", "/api/projects", { name: result.name, init: result.init, title: result.title || null,
    blueprint: result.init && result.blueprint ? result.blueprint : null });
  state.open.add(made.name); store.set("open", [...state.open]);
  if (made.job) { watchJob(made.job.id); showSide("jobs"); }
  await loadProjects();
}

async function addExamples() {
  const list = await api("GET", "/api/samples");
  if (!list.length) return toast("The example projects are not installed with this techwright", true);
  const result = await dialog("Add example projects", list.map((s) => ({
    type: "check", name: s.name, value: !s.installed,
    title: s.title, label: (s.installed ? "Already added: a second copy is made. " : "") + s.description,
  })), "Add");
  if (!result) return;
  const chosen = list.filter((s) => result[s.name]);
  for (const sample of chosen) {
    const added = await api("POST", "/api/samples", { name: sample.name });
    state.open.add(added.name);
    toast(`Added ${added.name}: ${added.files} files`);
  }
  store.set("open", [...state.open]);
  await loadProjects();
}

async function newFile(folder) {
  const name = await ask("New file", `Name, in ${folder}`, "untitled.md");
  if (!name) return;
  const path = folder + "/" + name;
  const start = isMarkdown(name) ? `# ${name.replace(/\.(md|markdown)$/i, "").replace(/[-_]/g, " ")}\n\n` : "";
  await api("PUT", "/api/file", { path, text: start });
  state.open.add(folder); store.set("open", [...state.open]);
  await refreshProject(path);
  await openFile(path);
}

async function newFolder(folder) {
  const name = await ask("New folder", `Name, in ${folder}`, "");
  if (!name) return;
  await api("POST", "/api/mkdir", { path: folder + "/" + name });
  state.open.add(folder); store.set("open", [...state.open]);
  await refreshProject(folder);
}

async function rename(path) {
  const name = await ask("Rename", "New name", baseName(path));
  if (!name || name === baseName(path)) return;
  const target = (parentOf(path) ? parentOf(path) + "/" : "") + name;
  if (isMarkdown(path) && isMarkdown(target) && path.includes("/")) {
    // A page: the links to it are changed to its new name too
    const done = await api("POST", "/api/rename", { path, to: target });
    if (done.updated.length) toast(`Renamed, and the links in ${done.updated.length} page(s) changed to match`);
    for (const doc of state.docs.values()) if (done.updated.includes(doc.path)) reloadIfChanged(doc);
  } else {
    await api("POST", "/api/move", { source: path, target });
  }
  retarget(path, target);
  if (!path.includes("/")) { if (state.open.delete(path)) state.open.add(target); store.set("open", [...state.open]); return loadProjects(); }
  await refreshProject(target);
}

async function remove(path, dir) {
  const ok = await confirmBox("Delete", `Delete ${dir ? "the folder" : ""} ${path}${dir ? " and everything in it" : ""}? This cannot be undone.`);
  if (!ok) return;
  try {
    await api("DELETE", "/api/path" + q({ path }));
  } finally {  // what is shown follows what is there, even when the server said no
    for (const doc of [...state.docs.values()]) if (doc.path === path || doc.path.startsWith(path + "/")) await closeDoc(doc.path, true);
    if (!path.includes("/")) {
      state.open.delete(path); delete state.trees[path]; store.set("open", [...state.open]);
      if (typeof homeProject !== "undefined" && homeProject === path) { homeProject = null; store.set("home", null); }
      await loadProjects();
      if (!state.active) showActive();
    } else await refreshProject(path);
  }
}

/** A file or folder moved: the open files below it follow it. */
function retarget(from, to) {
  for (const doc of [...state.docs.values()]) {
    if (doc.live && (doc.path === from || doc.path.startsWith(from + "/"))) {
      // A live document is the room of its path: open it again under its new name
      const moved = to + doc.path.slice(from.length);
      closeDoc(doc.path, true).then(() => openFile(moved)).catch(fail);
      continue;
    }
    if (doc.path === from || doc.path.startsWith(from + "/")) {
      state.docs.delete(doc.path);
      doc.path = to + doc.path.slice(from.length);
      state.docs.set(doc.path, doc);
      if (state.active === from || (state.active && state.active.startsWith(from + "/"))) state.active = to + state.active.slice(from.length);
    }
  }
  renderTabs(); showActive();
}

// --- the editor ------------------------------------------------------------------------------

let editor = null;
const host = $("#editor-host");

function makeEditor() {
  editor = TechwrightEditor.create(host, { onChange: edited, onSave: () => saveActive(),
    onEdit: () => { if (typeof typed === "function") typed(); },  // ui.js: lint as you type
    onWikiLink: (link) => followWikiLink(link).catch(fail),
    onFiles: (files, at) => attachFiles(files, at).catch(fail) });
  editor.getWrapperElement().hidden = true;
}

// The Word viewer is a bundle of its own, loaded the first time a .docx is opened
let wordViewer = null;
function loadWordViewer() {
  wordViewer ||= new Promise((resolve, reject) => {
    const script = el("script", { src: "/static/docx.js" });
    script.onload = () => resolve(window.techwrightDocx);
    script.onerror = () => { wordViewer = null; reject(new Error("the Word viewer did not load")); };
    document.head.append(script);
  });
  return wordViewer;
}

async function showWord(path, raw, page) {
  const [viewer, response] = await Promise.all([loadWordViewer(), fetch(raw + "?t=" + Date.now())]);
  if (!response.ok) throw new Error(`the server answered ${response.status}`);
  const data = await response.arrayBuffer();
  if (state.active !== path) return;  // another file was opened meanwhile
  page.replaceChildren();
  await viewer.render(data, page);
}

async function openFile(path, line = null, heading = null) {
  hideMenus();
  if (window.meReady) await meReady;
  let doc = state.docs.get(path);
  if (!doc) {
    doc = { path, dirty: false, kind: isImage(path) && !/\.svg$/i.test(path) ? "image" : isPdf(path) ? "pdf"
      : isWord(path) ? "word" : isText(path) ? "text" : "binary" };
    let data = null;
    if (doc.kind === "text") {
      try {
        data = await api("GET", "/api/file" + q({ path }));
        doc.text = data.text; doc.modified = data.modified;
      } catch (error) {
        if (/not a text|too large/.test(error.message)) doc.kind = "binary"; else return fail(error);
      }
      if (doc.kind === "text" && data && data.live && window.me) {
        // Live: everyone with the file open edits one document, which the server saves
        try {
          doc.editorDoc = await editor.newLiveDoc(path, { name: me.name, id: me.login }, (others) => {
            doc.others = others;
            if (state.active === doc.path) updateSaveState();
          }, () => reopenLive(doc.path));
          doc.live = true;
        } catch (error) { toast(error.message + ": editing without others", true); }
      }
      if (doc.kind === "text" && !doc.editorDoc) doc.editorDoc = editor.newDoc(doc.text, path);
    }
    state.docs.set(path, doc);
  }
  state.active = path;
  store.set("active", path);
  renderTabs();
  showActive();
  // On a phone: a page opens to read when reading, else to write
  showView(store.get("reading", false) && $("#layout").classList.contains("reading") ? "side" : "edit");
  if (line && doc.kind === "text") jumpTo(line);
  else if (heading && doc.kind === "text") {
    const at = doc.editorDoc.getValue().split("\n").findIndex((l) => /^#{1,6}\s/.test(l) && l.replace(/^#+\s*/, "").trim().toLowerCase() === heading.toLowerCase());
    if (at >= 0) jumpTo(at + 1);
  }
  if (!$("[data-body=links]").hidden) showBacklinks(path).catch(fail);
  if (!$("[data-body=review]").hidden && typeof showReview === "function") showReview(path).catch(fail);
}

/** The server refused a live document as an earlier room's, as after it restarted: the file is opened again as
 * the server has it, so nothing is merged twice. What was typed while the server was away is not kept. */
async function reopenLive(path) {
  const was = state.active;
  await closeDoc(path, true);
  await openFile(path);
  if (was && was !== path && state.docs.has(was)) await openFile(was);
  toast(`${baseName(path)} was opened again from the server, which had restarted. Check your last few words are there.`);
}

function showActive() {
  const doc = state.docs.get(state.active);
  const wrapper = editor.getWrapperElement();
  $("#welcome").hidden = !!doc;
  $("#editor-bar").hidden = !doc;
  const viewer = $("#viewer");
  viewer.hidden = true; wrapper.hidden = true;
  if (typeof activeChanged === "function") activeChanged();  // ui.js: the breadcrumbs, status bar and Changes tab
  if (!doc) { stopPreview(); return; }
  $("#file-path").textContent = doc.path;
  const markdown = isMarkdown(doc.path) && doc.kind === "text";
  host.classList.toggle("prose", markdown && store.get("prose", true));
  const reading = store.get("reading", false) && (isMarkdown(doc.path) || isModel(doc.path)) && doc.kind === "text";
  $("#layout").classList.toggle("reading", reading);
  const model = isModel(doc.path) && doc.kind === "text";  // a Structurizr workspace: its views are the preview
  $("#preview-kind").disabled = !markdown && !model;
  for (const option of $("#preview-kind").options) option.hidden = option.value !== "" && (option.value === "c4") !== model;
  $("#convert-button").disabled = !markdown;
  $("#lint-file").disabled = !markdown && !model;
  $("#arrange-file").hidden = !model;
  $("#history-file").disabled = doc.kind !== "text";
  $("#autosave").parentElement.hidden = !!doc.live;  // a live document is saved by the server
  if (doc.kind === "text") {
    wrapper.hidden = false;
    editor.swapDoc(doc.editorDoc);
    editor.refresh();
    if (!reading) editor.focus();
  } else {
    viewer.hidden = false;
    const raw = "/raw/" + urlPath(doc.path);
    const buttons = el("div", { class: "viewer-buttons" }, el("a", { href: "/api/download" + q({ path: doc.path }) }, el("button", {}, "Download")), " ",
      /\.(html?|pdf|svg)$/i.test(doc.path) ? el("a", { href: raw, target: "_blank" }, el("button", {}, "Open in a new tab")) : null);
    viewer.classList.toggle("document", doc.kind === "pdf" || doc.kind === "word");
    if (doc.kind === "image") viewer.replaceChildren(el("img", { src: raw + "?t=" + Date.now(), alt: doc.path }), buttons);
    else if (doc.kind === "pdf") {
      // The browser's own PDF viewer, with its pages, search, zoom and printing
      viewer.replaceChildren(buttons, el("iframe", { class: "pdf", src: raw + "?t=" + Date.now(), title: doc.path }));
    } else if (doc.kind === "word") {
      const page = el("div", { class: "word" }, el("p", { class: "facts" }, "Opening…"));
      viewer.replaceChildren(buttons, page);
      showWord(doc.path, raw, page).catch((error) => page.replaceChildren(el("p", { class: "facts" },
        `This document could not be shown here (${error.message}). Download it to open it in Word.`)));
    } else viewer.replaceChildren(el("p", { class: "facts" }, "This file is not shown here."), buttons);
  }
  updateSaveState();
  // A Markdown page previews as a document until you choose otherwise; "No preview" once chosen is kept
  const kind = markdown ? store.get("preview:" + doc.path, store.get("preview-default", "document")) || (reading ? "document" : "")
    : model ? store.get("preview:" + doc.path, "c4") : "";
  $("#preview-kind").value = kind;
  if (kind) startPreview(doc.path, kind); else stopPreview();
}

function renderTabs() {
  const tabs = $("#tabs");
  tabs.replaceChildren(...[...state.docs.values()].map((doc) => el("div", {
    class: "tab" + (doc.path === state.active ? " active" : "") + (doc.dirty ? " dirty" : ""),
    title: doc.path, onclick: () => openFile(doc.path),
    onauxclick: (e) => { if (e.button === 1) closeDoc(doc.path); },
  }, baseName(doc.path), el("button", { class: "x", title: "Close", onclick: (e) => { e.stopPropagation(); closeDoc(doc.path); } }, el("span", {}, "×")))));
  store.set("tabs", [...state.docs.keys()]);
}

async function closeDoc(path, force = false) {
  const doc = state.docs.get(path);
  if (!doc) return;
  if (doc.dirty && !force) {
    await saveDoc(doc);
    if (doc.dirty) return;
  }
  state.docs.delete(path);
  if (doc.editorDoc && doc.editorDoc.close) doc.editorDoc.close();
  if (state.active === path) state.active = [...state.docs.keys()].pop() || null;
  renderTabs();
  showActive();
  renderTree();
}

function jumpTo(line) {
  editor.jumpTo(line);
}

let saveTimer = null;
function edited() {
  const doc = state.docs.get(state.active);
  if (!doc) return;
  if (!doc.dirty) { doc.dirty = true; renderTabs(); renderTree(); }
  updateSaveState();
  clearTimeout(saveTimer);
  if ($("#autosave").checked) saveTimer = setTimeout(() => saveDoc(doc), 900);
}

function updateSaveState() {
  const doc = state.docs.get(state.active), box = $("#save-state");
  if (typeof renderStatus === "function") renderStatus();  // ui.js: the status bar says it too
  if (!doc || doc.kind !== "text") { box.textContent = ""; return; }
  box.className = "save-state" + (doc.error ? " error" : doc.dirty ? " unsaved" : "");
  if (doc.live) {
    box.className = "save-state live";
    box.textContent = doc.others && doc.others.length ? "Live, with " + doc.others.join(", ") : "Live";
    box.title = "Everyone with this file open edits it together; it is saved as you type";
    return;
  }
  box.title = "";
  box.textContent = doc.error ? "Not saved: " + doc.error : doc.saving ? "Saving…" : doc.dirty ? "Unsaved" : "Saved";
}

const saveActive = () => { const doc = state.docs.get(state.active); if (doc) saveDoc(doc); };

async function saveDoc(doc) {
  if (doc.kind !== "text" || doc.saving || doc.live) return;  // a live document is saved by the server
  const text = doc.editorDoc.getValue();
  doc.saving = true; updateSaveState();
  try {
    const result = await api("PUT", "/api/file", { path: doc.path, text });
    doc.text = text; doc.modified = result.modified; doc.error = null;
    const now = doc.editorDoc.getValue();
    doc.dirty = now !== text;
    if (doc.dirty && $("#autosave").checked) { clearTimeout(saveTimer); saveTimer = setTimeout(() => saveDoc(doc), 900); }
  } catch (error) { doc.error = error.message; }
  doc.saving = false;
  updateSaveState(); renderTabs(); renderTree();
}

/** After an upload or a build, a file open but not edited is read again if it changed on the server. */
async function reloadIfChanged(doc) {
  if (doc.kind !== "text" || doc.dirty || doc.live) return;  // a live document hears of changes itself
  try {
    const data = await api("GET", "/api/file" + q({ path: doc.path }));
    if (data.modified !== doc.modified && data.text !== doc.text) {
      doc.text = data.text; doc.modified = data.modified;
      doc.editorDoc.setValue(data.text);
    }
  } catch { /* gone: left as it is */ }
}

window.addEventListener("beforeunload", (e) => { if ([...state.docs.values()].some((d) => d.dirty)) { e.preventDefault(); e.returnValue = ""; } });

$("#autosave").checked = store.get("autosave", true);
$("#autosave").addEventListener("change", () => { store.set("autosave", $("#autosave").checked); if ($("#autosave").checked) saveActive(); });

// --- the live preview ------------------------------------------------------------------------

const preview = { id: null, version: -1, timer: null, path: null, scroll: 0 };

// The preview page dark or light. Auto: dark for a document when this page is dark; slides and posters as
// they are built, since their theme is part of the design.
const PAGE_MODES = ["auto", "light", "dark"];
let pageMode = store.get("preview-page", "auto");
function appDark() {
  const chosen = document.documentElement.dataset.theme;
  return chosen ? chosen === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
}
// Show a preview page. A different preview gets a new frame: moving one sandboxed frame from page to page
// does not always load the new one.
function showFrame(url, id) {
  let frame = $("#preview-frame");
  const build = url.split("#")[0];
  // The same build already showing, or loading: setting it again with only the part after # changed would stop
  // the load and leave the frame blank, as when a page is opened and then read at once
  if (frame.dataset.preview === id && frame.dataset.build === build) return;
  if (frame.dataset.preview !== id) {
    const fresh = el("iframe", { id: "preview-frame", title: "Preview", "data-preview": id });
    frame.replaceWith(fresh);
    frame = fresh;
  }
  frame.dataset.build = build;
  frame.src = url;
}

// The address of the preview page: the build, where to scroll to, and light or dark
function previewUrl() {
  const view = preview.view ? "&view=" + encodeURIComponent(preview.view) : "";  // the view a model's preview shows
  // A link to a heading was followed: the page opens there, once
  const heading = preview.heading && preview.heading.path === preview.path ? "&a=" + encodeURIComponent(preview.heading.id) : "";
  preview.heading = null;
  return `/preview/${preview.id}?v=${preview.version}#y=${preview.scroll}&t=${previewDark() ? "dark" : "light"}${view}${heading}`;
}
function previewDark() {
  if (pageMode !== "auto") return pageMode === "dark";
  return appDark() && $("#preview-kind").value === "document";
}
function applyPreviewTheme() {
  $("#preview-page").textContent = "Page: " + pageMode[0].toUpperCase() + pageMode.slice(1);
  const frame = $("#preview-frame");
  if (frame.contentWindow) frame.contentWindow.postMessage({ techwrightDark: previewDark() }, "*");
}
$("#preview-page").addEventListener("click", () => {
  pageMode = PAGE_MODES[(PAGE_MODES.indexOf(pageMode) + 1) % PAGE_MODES.length];
  store.set("preview-page", pageMode);
  applyPreviewTheme();
});
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", applyPreviewTheme);

$("#preview-kind").addEventListener("change", () => setPreview($("#preview-kind").value));

function setPreview(kind) {
  const doc = state.docs.get(state.active);
  if (!doc) return;
  $("#preview-kind").value = kind;
  store.set("preview:" + doc.path, kind);
  if (kind !== "c4") store.set("preview-default", kind);  // the default for Markdown files
  if (kind) { startPreview(doc.path, kind); showSide("preview"); } else stopPreview();
}

async function startPreview(path, kind) {
  if (state.docs.get(path)?.dirty) await saveDoc(state.docs.get(path));
  stopPreview(preview.path !== path);  // another file: never leave the last file's preview showing under its error
  preview.path = path;
  try {
    const status = await api("POST", "/api/preview", { path, kind });
    if (preview.path !== path) return;
    preview.id = status.id; preview.version = -1; preview.loaded = null; preview.scroll = store.get("scroll:" + status.id, 0);
    preview.view = store.get("view:" + status.id, "");
    pollPreview();
  } catch (error) { showPreviewState(null, error.message); }
}

function stopPreview(clear = true) {
  clearTimeout(preview.timer);
  preview.id = null; preview.path = null;
  if (clear) {
    $("#preview-frame").src = "about:blank";
    delete $("#preview-frame").dataset.build;
    $("#preview-error").hidden = true;
    $("#preview-state").textContent = "Choose a preview for a Markdown file or a Structurizr workspace.";
  }
}

async function pollPreview() {
  const id = preview.id;
  if (!id) return;
  try {
    const status = await api("GET", "/api/preview/" + id);
    if (preview.id !== id) return;
    if (status.version !== preview.version && status.ready) {
      preview.version = status.version;
      showFrame(previewUrl(), id);
    }
    showPreviewState(status, status.error);
  } catch (error) {
    if (preview.id !== id) return;
    if (/ended/.test(error.message) && preview.path) return startPreview(preview.path, $("#preview-kind").value);
    showPreviewState(null, error.message);
  }
  preview.timer = setTimeout(pollPreview, 900);
}

function showPreviewState(status, error) {
  const line = $("#preview-state");
  line.replaceChildren();
  if (status && status.building) line.append(el("span", { class: "spin" }), " Building…");
  else if (status) line.append(status.ready ? `Up to date · ${baseName(preview.path || "")}` : "Waiting for the first build…");
  const box = $("#preview-error");
  box.hidden = !error;
  if (error) box.textContent = error;
}

window.addEventListener("message", (event) => {
  if (event.source !== $("#preview-frame").contentWindow || !event.data) return;
  if (typeof event.data.techwrightLoaded === "string") {
    preview.loaded = { version: preview.version, title: event.data.techwrightLoaded };
    applyPreviewTheme();
  }
  if (typeof event.data.techwrightScroll === "number") {
    preview.scroll = event.data.techwrightScroll;
    if (preview.id) store.set("scroll:" + preview.id, preview.scroll);
  }
  if (typeof event.data.techwrightLink === "string" && preview.path) followLink(preview.path, event.data.techwrightLink).catch(fail);
  if (typeof event.data.techwrightView === "string") {  // the view chosen in a model's preview
    preview.view = event.data.techwrightView;
    if (preview.id) store.set("view:" + preview.id, preview.view);
  }
});

// --- converting, building, linting and jobs --------------------------------------------------

let info = { convert: {} };
const watching = new Map(); // job id -> { length, open }

function buildConvertMenu() {
  const menu = $("#convert-menu");
  menu.replaceChildren(...Object.entries(info.convert).map(([kind, label]) => el("button", { onclick: () => { hideMenus(); convert(state.active, kind); } }, label)));
}
$("#convert-button").addEventListener("click", () => { const menu = $("#convert-menu"); const open = menu.hidden; hideMenus(); menu.hidden = !open; });
$("#lint-file").addEventListener("click", () => state.active && lint(state.active));
$("#more-button").addEventListener("click", () => { const menu = $("#more-menu"); const open = menu.hidden; hideMenus(); menu.hidden = !open; });
$("#more-menu").addEventListener("click", (e) => { if (e.target.closest("button")) hideMenus(); });

async function saveAll(project) {
  for (const doc of state.docs.values()) if (doc.dirty && (!project || projectOf(doc.path) === project)) await saveDoc(doc);
}

async function convert(path, kind) {
  await saveAll(projectOf(path));
  const job = await api("POST", "/api/convert", { path, kind });
  watchJob(job.id, true);
  showSide("jobs");
  toast(`Converting ${baseName(path)} to ${info.convert[kind]}`);
}

async function build(project, format = null, lintFirst = false, site = false) {
  await saveAll(project);
  const job = await api("POST", "/api/build", { project, format, lint: lintFirst, site });
  watchJob(job.id, true);
  showSide("jobs");
}

async function exportPdf(project) {
  await saveAll(project);
  const job = await api("POST", "/api/build", { project, combine: true });
  watchJob(job.id, true);
  showSide("jobs");
  toast(`Building every document of ${project} as PDF, then joining them`);
}

async function runJob(url, body) {
  await saveAll(projectOf(body.path));
  const job = await api("POST", url, body);
  watchJob(job.id, true);
  showSide("jobs");
}

async function lint(path) {
  await saveAll(projectOf(path));
  const job = await api("POST", "/api/lint", { path });
  watchJob(job.id, false);
  $("#lint-summary").replaceChildren(el("span", { class: "spin" }), ` Linting ${path}…`);
  $("#lint-list").replaceChildren();
  showSide("lint");
}

function watchJob(id, open = false) {
  if (!watching.has(id)) watching.set(id, { length: 0, open });
  else if (open) watching.get(id).open = true;
  pollJobs(true);
}

let jobsTimer = null, jobsList = [];
async function pollJobs(now = false) {
  clearTimeout(jobsTimer);
  if (!now) { /* scheduled */ }
  try {
    jobsList = await api("GET", "/api/jobs");
    for (const job of jobsList) {
      const watched = watching.get(job.id);
      if (!watched) continue;
      const detail = await api("GET", `/api/jobs/${job.id}?since=${watched.length}`);
      watched.log = (watched.log || "") + detail.log;
      watched.length = detail.length;
      if (!["queued", "running"].includes(detail.state) && !watched.done) {
        watched.done = true;
        jobDone(detail);
      }
    }
    renderJobs();
  } catch { /* the server restarts: try again */ }
  const busy = jobsList.some((j) => ["queued", "running"].includes(j.state));
  const count = jobsList.filter((j) => ["queued", "running"].includes(j.state)).length;
  $("#jobs-running").hidden = !count; $("#jobs-running").textContent = count;
  jobsTimer = setTimeout(pollJobs, busy ? 1000 : 8000);
}

function jobDone(job) {
  const good = job.state === "ok";
  if (job.result && job.result.lint) showLint(job.result.lint, job);
  else if (/^Lint /.test(job.title) && !job.result) {
    $("#lint-summary").textContent = "The lint did not run: see Jobs.";
  }
  if (!(job.result && job.result.lint)) toast(`${job.title}: ${good ? "done" : job.state}`, !good);
  refreshProject(job.project);
  if (/^New project/.test(job.title)) loadProjects();
  for (const doc of state.docs.values()) if (projectOf(doc.path) === job.project) reloadIfChanged(doc);
}

function ago(seconds) {
  const s = Math.max(0, Date.now() / 1000 - seconds);
  if (s < 60) return Math.round(s) + " s ago";
  if (s < 3600) return Math.round(s / 60) + " min ago";
  return Math.round(s / 3600) + " h ago";
}

function renderJobs() {
  const box = $("#jobs");
  if (!jobsList.length) { box.replaceChildren(el("div", { class: "lint-summary" }, "No jobs yet. Build, convert or lint something.")); return; }
  const scrolls = new Map([...box.querySelectorAll("pre")].map((pre) => [pre.dataset.id, { top: pre.scrollTop, end: pre.scrollTop + pre.clientHeight >= pre.scrollHeight - 4 }]));
  box.replaceChildren(...jobsList.map((job) => {
    const watched = watching.get(job.id);
    const running = ["queued", "running"].includes(job.state);
    const took = job.started ? ((job.finished || Date.now() / 1000) - job.started).toFixed(0) + " s" : "";
    const head = el("div", { class: "job-head", onclick: () => { if (!watching.has(job.id)) watching.set(job.id, { length: 0, open: true }); else watching.get(job.id).open = !watching.get(job.id).open; pollJobs(true); } },
      el("span", { class: "state " + job.state }, running ? el("span", { class: "spin" }) : null, running ? "" : job.state),
      el("span", { class: "title", title: job.title }, job.title),
      el("span", { class: "time" }, took || ago(job.created)),
      running ? el("button", { class: "ghost", onclick: (e) => { e.stopPropagation(); api("POST", `/api/jobs/${job.id}/stop`).then(() => pollJobs(true)); } }, "Stop") : null);
    const node = el("div", { class: "job" }, head);
    const outputs = job.result && job.result.outputs;
    if (outputs) node.append(el("div", { class: "outputs" }, ...outputs.map((path) => el("span", {},
      el("a", { href: "/api/download" + q({ path }) }, "⬇ " + baseName(path)),
      /\.(html|pdf)$/i.test(path) ? el("a", { href: "/raw/" + urlPath(path), target: "_blank" }, " ↗ open") : null))));
    if (watched && watched.open) {
      const pre = el("pre", { "data-id": job.id }, watched.log || "");
      node.append(pre);
      const was = scrolls.get(job.id);
      requestAnimationFrame(() => { pre.scrollTop = !was || was.end ? pre.scrollHeight : was.top; });
    }
    return node;
  }));
}

function showLint(report, job) {
  const summary = report.summary || {};
  const issues = report.issues || [];
  $("#lint-summary").textContent = `${job.title.replace(/^Lint /, "")}: ${summary.files_scanned ?? "?"} file(s), ` +
    `${summary.error || 0} error(s), ${summary.warning || 0} warning(s), ${summary.info || 0} note(s)` +
    (summary.files_failed ? `, ${summary.files_failed} could not be read` : "");
  const order = { error: 0, warning: 1, info: 2 };
  issues.sort((a, b) => (order[a.severity] - order[b.severity]) || String(a.path).localeCompare(String(b.path)) || a.line - b.line);
  $("#lint-list").replaceChildren(...issues.map((issue) => el("div", { class: "issue", onclick: () => issue.path && openFile(issue.path, issue.line) },
    el("div", {}, el("span", { class: "sev " + issue.severity }, issue.severity), issue.message),
    issue.suggestion ? el("div", { class: "hint" }, "→ " + issue.suggestion) : null,
    el("div", { class: "where" }, `${issue.path || issue.file}:${issue.line}${issue.column ? ":" + issue.column : ""} · ${issue.rule}`))),
    ...(report.errors || []).map((e) => el("div", { class: "issue" }, el("span", { class: "sev error" }, "failed"), `${e.path || e.file}: ${e.message}`)));
  const serious = (summary.error || 0) + (summary.warning || 0);
  $("#count-check").hidden = !serious; $("#count-check").textContent = serious;
  if (!issues.length && !(report.errors || []).length) $("#lint-list").append(el("div", { class: "lint-summary" }, "No issues. ✓"));
  showSide("lint");
}

// --- layout ----------------------------------------------------------------------------------

// The right-hand pane's four groups and Help, each with the tabs it holds; the first is opened with the group
const SIDE_GROUPS = { preview: ["preview"], check: ["lint", "links", "jobs"], changes: ["changes", "history", "review"],
  find: ["search", "tasks"], help: ["help"] };
const groupOf = (name) => Object.keys(SIDE_GROUPS).find((g) => SIDE_GROUPS[g].includes(name)) || "preview";
function showSide(name) {
  if (!document.querySelector(`.side-body[data-body="${name}"]`)) name = "preview";
  const group = groupOf(name);
  document.querySelectorAll(".side-groups button").forEach((b) => b.classList.toggle("active", b.dataset.group === group));
  document.querySelectorAll(".side-tabs button").forEach((b) => {
    b.hidden = !SIDE_GROUPS[group].includes(b.dataset.side);
    b.classList.toggle("active", b.dataset.side === name);
  });
  $(".side-tabs").classList.toggle("single", SIDE_GROUPS[group].length < 2);
  document.querySelectorAll(".side-body").forEach((b) => (b.hidden = b.dataset.body !== name));
  store.set("side", name);
  store.set("side:" + group, name);
}
document.querySelectorAll(".side-tabs button").forEach((b) => b.addEventListener("click", () => showSide(b.dataset.side)));
document.querySelectorAll(".side-groups button").forEach((b) => b.addEventListener("click", () => {
  const name = store.get("side:" + b.dataset.group, SIDE_GROUPS[b.dataset.group][0]);
  showSide(name);
  document.querySelector(`.side-tabs button[data-side="${name}"]`).click();  // fills it, as a click on the tab does
}));
$("#jobs-badge").addEventListener("click", () => { showSide("jobs"); showView("side"); });

// On a phone one pane shows at a time, chosen in the bar at the bottom
function showView(name) {
  if (name === "find") return findAnything();  // ui.js: a page or a command, over whichever pane shows
  $("#layout").dataset.view = name;
  document.querySelectorAll("#phone-nav button").forEach((b) => b.classList.toggle("active", b.dataset.view === name));
  if (name === "edit") editor.refresh();
}
const PHONE_ICONS = { files: "folder", edit: "page", side: "read", find: "search" };
document.querySelectorAll("#phone-nav button").forEach((b) => {
  b.prepend(svgIcon(PHONE_ICONS[b.dataset.view]));
  b.addEventListener("click", () => showView(b.dataset.view));
});
$("#find").addEventListener("click", () => editor.find());

function splitters() {
  const layout = $("#layout");
  const widths = store.get("widths", {});
  if (widths.sidebar) layout.style.setProperty("--w-sidebar", widths.sidebar + "px");
  if (widths.side) layout.style.setProperty("--w-side", widths.side + "px");
  document.querySelectorAll(".splitter").forEach((bar) => {
    bar.addEventListener("pointerdown", (event) => {
      bar.setPointerCapture(event.pointerId);
      bar.classList.add("dragging");
      $("#preview-frame").style.pointerEvents = "none";
      const move = (e) => {
        if (bar.dataset.split === "sidebar") widths.sidebar = Math.max(180, Math.min(600, e.clientX));
        else widths.side = Math.max(260, Math.min(window.innerWidth - 400, window.innerWidth - e.clientX));
        layout.style.setProperty("--w-sidebar", (widths.sidebar || 280) + "px");
        if (widths.side) layout.style.setProperty("--w-side", widths.side + "px");
        editor && editor.refresh();
      };
      const up = () => { bar.classList.remove("dragging"); $("#preview-frame").style.pointerEvents = ""; bar.removeEventListener("pointermove", move); store.set("widths", widths); };
      bar.addEventListener("pointermove", move);
      bar.addEventListener("pointerup", up, { once: true });
    });
  });
}

// Light or dark, the colour and the spacing are the Neutralino UI kit's (nt/nt.js): ◐ opens its Appearance panel.
function theme() {
  // A choice made before the kit came in is carried over once
  const old = store.get("theme", null);
  if (old && window.NT) {
    try { if (!localStorage.getItem("nt-ui-prefs")) window.NT.set({ mode: old }); localStorage.removeItem("techwright.theme"); } catch { /* private window */ }
  }
  addEventListener("nt-theme-change", applyPreviewTheme);
}
// Light or dark at once (Find anything), without opening the Appearance panel
function toggleTheme() {
  if (window.NT) window.NT.set({ mode: appDark() ? "light" : "dark" });
}

// --- start -----------------------------------------------------------------------------------

$("#new-project").addEventListener("click", () => newProject().catch(fail));
$("#add-examples").addEventListener("click", () => addExamples().catch(fail));
$("#refresh").addEventListener("click", () => loadProjects().catch(fail));

(async function start() {
  theme();
  splitters();
  makeEditor();
  showSide(store.get("side", "preview"));
  try {
    info = await api("GET", "/api/info");
    $("#version").textContent = "v" + info.version;
    document.querySelector('meta[name="nt-app-version"]')?.setAttribute("content", info.version);
    document.querySelector('meta[name="nt-app-date"]')?.setAttribute("content", info.version_date || "");
    buildConvertMenu();
    applyPreviewTheme();
    await loadProjects();
    const active = store.get("active", null);  // read first: opening each tab again makes it the active one
    for (const path of store.get("tabs", [])) { try { await openFile(path); } catch { /* gone */ } }
    if (active && state.docs.has(active)) await openFile(active);
    if (!state.active) showActive();  // the first run, or the last project's home page
  } catch (error) { fail(error); }
  pollJobs(true);
})();
