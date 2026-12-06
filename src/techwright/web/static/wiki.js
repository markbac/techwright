/* techwright web: the wiki. Following [[links]], the page picker (Ctrl+K), search, backlinks, tasks, today's page
 * and capture to the inbox. It uses app.js's helpers ($, el, api, dialog, toast, fail, state, openFile ...).
 */
"use strict";

// --- following a link ------------------------------------------------------------------------------

async function followWikiLink(link) {
  const source = state.active;
  if (!source) return;
  const found = await api("GET", "/api/resolve" + q({ source, link }));
  if (found.element) return openFile(found.pages[0], found.line);  // [[c4:…]]: where the model defines it
  if (found.pages.length === 1) return openFile(found.pages[0], null, found.heading);
  if (found.pages.length > 1) return pickFrom(`[[${link}]] could be any of these`, found.pages.map((path) => ({ path, title: path })));
  const ok = await confirmBox("New page", `There is no page called "${link.split("|")[0]}" yet. Make it?`, "Make it");
  if (!ok) return;
  const made = await api("POST", "/api/pages/new", { source, link });
  await refreshProject(made.path);
  await openFile(made.path);
}

// --- the page picker (Ctrl+K) ------------------------------------------------------------------------

function pagePicker() {
  // Open at once, so what is typed goes into the picker, and fill it when the list comes
  return pickFrom("Go to a page", api("GET", "/api/pages"));
}

function pickFrom(title, pagesOrPromise) {
  let pages = Array.isArray(pagesOrPromise) ? pagesOrPromise : [];
  return panel(title, (body) => {
    const input = el("input", { type: "text", class: "picker-input", placeholder: "Type part of a title or path", autocomplete: "off" });
    const list = el("div", { class: "picker-list" });
    let shown = [], chosen = 0;
    const words = () => input.value.toLowerCase().split(/\s+/).filter(Boolean);
    const render = () => {
      const w = words();
      shown = pages.filter((p) => w.every((word) => (p.title + " " + p.path).toLowerCase().includes(word))).slice(0, 60);
      chosen = Math.min(chosen, Math.max(0, shown.length - 1));
      list.replaceChildren(...shown.map((page, i) => el("button", { type: "button", class: "picker-item" + (i === chosen ? " chosen" : ""),
        onclick: () => go(page) }, el("b", {}, page.title), el("span", { class: "muted" }, " " + page.path))));
      if (!shown.length) list.append(el("p", { class: "muted" }, "No page matches."));
    };
    const go = (page) => { $("#modal-ok").click(); openFile(page.path).catch(fail); };
    input.addEventListener("input", () => { chosen = 0; render(); });
    input.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown") { chosen = Math.min(chosen + 1, shown.length - 1); render(); e.preventDefault(); }
      else if (e.key === "ArrowUp") { chosen = Math.max(chosen - 1, 0); render(); e.preventDefault(); }
      else if (e.key === "Enter") { e.preventDefault(); if (shown[chosen]) go(shown[chosen]); }
    });
    body.replaceChildren(input, list);
    input.focus();
    render();
    if (!Array.isArray(pagesOrPromise)) pagesOrPromise.then((found) => { pages = found; render(); }, fail);
  });
}

// --- search --------------------------------------------------------------------------------------------

let searchTimer = null;
function searchSoon() { clearTimeout(searchTimer); searchTimer = setTimeout(() => runSearch().catch(fail), 250); }

async function runSearch() {
  const words = $("#search-input").value.trim();
  const box = $("#search-results");
  if (!words) { box.replaceChildren(); return; }
  const hits = await api("GET", "/api/search" + q({ q: words }));
  box.replaceChildren(...(hits.length ? hits.map((hit) => el("button", { class: "hit", onclick: () => openFile(hit.path, hit.line).catch(fail) },
    el("div", {}, el("b", {}, hit.title), hit.heading ? el("span", { class: "muted" }, " › " + hit.heading) : null),
    el("div", { class: "muted" }, hit.path),
    el("div", { class: "snippet" }, ...snippet(hit.snippet)))) : [el("p", { class: "muted" }, "Nothing found.")]));
}

function snippet(text) {
  // The server marks the words found with [ and ]: shown in bold, with no HTML from the page itself
  return text.split(/(\[[^\]]*\])/).map((part) => part.startsWith("[") && part.endsWith("]") ? el("mark", {}, part.slice(1, -1)) : part);
}

// --- backlinks and tasks ---------------------------------------------------------------------------------

async function showBacklinks(path) {
  const box = $("#backlinks");
  if (!path) { box.replaceChildren(el("p", { class: "muted" }, "Open a page to see what links to it.")); return; }
  if (isModel(path)) return showElements(path);  // a model: its elements, and the pages that link to each (c4.js)
  const links = await api("GET", "/api/backlinks" + q({ path }));
  box.replaceChildren(el("div", { class: "history-head" }, el("b", {}, "Links to " + baseName(path))),
    ...(links.length ? links.map((link) => el("button", { class: "hit", onclick: () => openFile(link.path, link.line).catch(fail) },
      el("div", {}, link.path, el("span", { class: "muted" }, ` line ${link.line}`)), el("div", { class: "snippet" }, link.link)))
      : [el("p", { class: "muted" }, "No page links here yet.")]));
}

async function showTasks() {
  const project = state.active ? projectOf(state.active).split("~")[0] : "";
  const tasks = await api("GET", "/api/tasks" + q({ project }));
  const today = new Date().toISOString().slice(0, 10);
  $("#tasks").replaceChildren(el("div", { class: "history-head" }, el("b", {}, project ? `Open tasks in ${project}` : "Open tasks"),
    el("span", { class: "muted" }, ` ${tasks.length}`)),
    ...(tasks.length ? tasks.map((task) => el("button", { class: "hit" + (task.due && task.due < today ? " overdue" : ""), onclick: () => openFile(task.path, task.line).catch(fail) },
      el("div", {}, "☐ " + task.text), el("div", { class: "muted" }, task.path + (task.due ? ` · due ${task.due}` : ""))))
      : [el("p", { class: "muted" }, "No open tasks: write - [ ] something, with due:2027-01-31 for a date.")]));
}

// --- today's page and the inbox --------------------------------------------------------------------------

async function openToday() {
  const page = await api("POST", "/api/daily");
  await loadProjects();
  await openFile(page.path);
}

async function captureNote() {
  const r = await dialog("Capture", [{ name: "text", label: "A note for your inbox, to sort out later" }], "Capture");
  if (!r || !r.text) return;
  const done = await api("POST", "/api/capture", { text: r.text });
  toast("Added to your inbox");
  refreshProject(done.path);
}

// --- blueprints --------------------------------------------------------------------------------------------

async function blueprintChoices() {
  const list = await api("GET", "/api/blueprints").catch(() => []);
  return list.map((b) => [b.name, b.title]);
}

async function newTypedPage(path, blueprint) {
  const r = await dialog(`New page: ${blueprint.title}`, [
    { type: "select", name: "type", label: "Type", value: blueprint.types[0].name,
      options: blueprint.types.map((t) => [t.name, t.description ? `${t.title}: ${t.description}` : t.title]) },
    { name: "title", label: "Title" },
  ], "Make it");
  if (!r || !r.title) return;
  const made = await api("POST", "/api/pages/typed", { path, type: r.type, title: r.title });
  await refreshProject(made.path);
  await openFile(made.path);
}

async function archivePath(path) {
  const ok = await confirmBox("Archive", `Move ${path} to the archive? Links to it are changed to find it there.`, "Archive");
  if (!ok) return;
  const done = await api("POST", "/api/archive", { path });
  retarget(path, done.path);
  toast(done.updated.length ? `Archived, and the links in ${done.updated.length} page(s) changed to match` : "Archived");
  for (const doc of state.docs.values()) if (done.updated.includes(doc.path)) reloadIfChanged(doc);
  await refreshProject(done.path);
}

async function useBlueprint(path) {
  const r = await dialog("Use a blueprint", [
    { type: "text-only", label: `Give ${path} the page types, templates and checks of a blueprint. Files already there are kept.` },
    { type: "select", name: "blueprint", label: "Blueprint", value: "diataxis", options: await blueprintChoices() },
  ], "Use it");
  if (!r) return;
  const done = await api("POST", "/api/blueprint/use", { path, blueprint: r.blueprint });
  toast(`Wrote ${done.written.length} file(s)`);
  await refreshProject(path);
}

// --- start -------------------------------------------------------------------------------------------------

$("#search-input").addEventListener("input", searchSoon);
$("#go-to-page").addEventListener("click", () => pagePicker().catch(fail));
document.addEventListener("keydown", (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") { event.preventDefault(); pagePicker().catch(fail); }
}, true);  // before the editor, so Ctrl+K never reaches it
document.querySelectorAll(".side-tabs button").forEach((b) => b.addEventListener("click", () => {
  if (b.dataset.side === "links") showBacklinks(state.active).catch(fail);
  if (b.dataset.side === "tasks") showTasks().catch(fail);
  if (b.dataset.side === "search") setTimeout(() => $("#search-input").focus(), 0);
}));
