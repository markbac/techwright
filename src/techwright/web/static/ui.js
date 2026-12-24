/* techwright web: finding your way. The breadcrumbs, the status bar and Sync, the Changes tab, the user guide in
 * the pane, help links in dialogs, Find anything (Ctrl+K), the shortcuts, the first run and a project's home page.
 * It uses app.js's helpers ($, el, api, dialog, panel, toast, fail, state, openFile ...).
 */
"use strict";

// --- where you are -------------------------------------------------------------------------------------

let homeProject = store.get("home", null);  // the project whose home page shows when no file is open
const activeProject = () => (state.active ? projectOf(state.active) : homeProject);

function activeChanged() {
  renderCrumbs();
  renderStatus();
  refreshGit().catch(() => {});
  if (!state.active) renderWelcome();
  renderWriteBar();
  typed(0);
}

function renderCrumbs() {
  const box = $("#crumbs");
  box.replaceChildren();
  const path = state.active || homeProject;
  if (!path) return;
  const parts = path.split("/");
  parts.forEach((part, i) => {
    if (i) box.append(el("span", { class: "sep" }, "›"));
    const here = parts.slice(0, i + 1).join("/");
    if (i === parts.length - 1 && state.active) box.append(el("span", { class: "here" }, part));
    else if (i === 0) box.append(el("button", { title: "The project's home page", onclick: () => openHome(here) }, part.replace("~", " · ")));
    else box.append(el("button", { title: "Show it in the explorer", onclick: () => reveal(here) }, part));
  });
}

/** Open the folders down to ``path`` in the explorer, and pick it. */
async function reveal(path) {
  const parts = path.split("/");
  for (let i = 1; i <= parts.length; i++) state.open.add(parts.slice(0, i).join("/"));
  store.set("open", [...state.open]);
  if (!state.trees[parts[0]]) await loadTree(parts[0], false);
  state.selected = path;
  renderTree();
  const row = document.querySelector(`.node[data-path="${CSS.escape(path)}"]`);
  if (row) row.scrollIntoView({ block: "center" });
  showView("files");
}

// --- the status bar and the project's Git ------------------------------------------------------------------

let git = null, gitTimer = null;

async function refreshGit() {
  clearTimeout(gitTimer);
  const project = activeProject();
  if (!project) { git = null; renderStatus(); renderChanges(); return; }
  try {
    const found = await api("GET", "/api/git" + q({ project }));
    if (activeProject() === project) { git = { ...found, project }; renderStatus(); if (!$("[data-body=changes]").hidden) renderChanges(); }
  } catch { git = null; renderStatus(); }
  gitTimer = setTimeout(() => refreshGit().catch(() => {}), 15000);
}

function renderStatus() {
  const doc = state.docs.get(state.active);
  const branch = $("#sb-branch"), saved = $("#sb-saved"), sync = $("#sb-sync"), lintButton = $("#sb-lint");
  branch.replaceChildren(); saved.replaceChildren();
  const project = activeProject();
  if (project && git && git.project === project && git.repository) {
    branch.append(svgIcon("change"), project.includes("~") ? `${git.branch} (a change)` : git.branch);
  } else if (project) {
    branch.append(svgIcon("project"), project + (git && !git.repository ? " · no history yet" : ""));
  }
  if (doc && doc.kind === "text") {
    const waiting = doc.dirty || doc.saving, error = !!doc.error;
    const last = git && git.recent && git.recent[0];
    saved.append(...[el("span", { class: "dot" + (error ? " error" : waiting ? " waiting" : "") }),
      error ? "Not saved" : doc.live ? "Live: saved as you type" : waiting ? "Saving…" : "Saved",
      !error && last ? el("span", { title: `The last commit: ${last.message}, by ${last.author}` }, ` · committed ${ago(last.time)}`) : null,
      git && git.waiting && git.waiting.length ? el("span", { title: "Saved, and committed after a couple of quiet minutes" }, ` · ${git.waiting.length} to commit`) : null].filter(Boolean));
  }
  sync.hidden = !(git && git.repository && git.project === project);
  if (!sync.hidden) {
    const parts = [];
    if (git.behind) parts.push(`↓ ${git.behind}`);
    if (git.ahead) parts.push(`↑ ${git.ahead}`);
    sync.className = "sb-item sb-button" + (git.behind ? " behind" : git.ahead ? " ahead" : "");
    sync.textContent = git.remote ? (parts.length ? `⇅ Sync  ${parts.join(" ")}` : "⇅ Synced") : "No remote";
    sync.title = git.remote ? `Save, bring in others' changes and send yours, with ${git.remote}` : "This project is only here: clone it from GitHub to share it";
    sync.disabled = !git.remote;
  }
  const markdown = doc && isMarkdown(doc.path);
  lintButton.hidden = !markdown;
  lintButton.textContent = "✓ Lint";
  const edited = git && git.edited ? git.edited.length : 0;
  $("#count-changes").hidden = !edited;
  $("#count-changes").textContent = edited;
}

async function syncNow() {
  const project = activeProject();
  if (!project) return;
  await saveAll(project);
  $("#sb-sync").textContent = "⇅ Syncing…";
  const done = await api("POST", "/api/sync", { path: project });
  const said = { "up to date": "Up to date", "fast-forward": "Brought in others' changes", merged: "Merged others' changes",
    waiting: "Saved; others' changes come in once the edits are committed", "no remote": "No remote to sync with" };
  toast((said[done.state] || done.state) + (done.pushed ? ", and sent yours" : ""));
  for (const doc of state.docs.values()) if (projectOf(doc.path) === project) reloadIfChanged(doc);
  await refreshProject(project);
  await refreshGit();
}

// --- the Changes tab ---------------------------------------------------------------------------------------------

function renderChanges() {
  const box = $("#changes");
  const project = activeProject();
  if (!project) { box.replaceChildren(empty("No project open", "Open a file, and its project's edits, branch and history show here.")); return; }
  if (!git || git.project !== project) { box.replaceChildren(el("p", { class: "muted" }, "Reading the project's Git…")); return; }
  const inChange = project.includes("~");
  const doc = state.docs.get(state.active);
  const actions = el("div", { class: "change-actions" },
    inChange ? el("button", { class: "primary", onclick: () => requestReview(project).then(refreshGit).catch(fail) }, "Request review…")
      : el("button", { class: "primary", onclick: () => startChange(project).catch(fail) }, "Start a change…"),
    el("button", { onclick: () => checkpoint(project).then(refreshGit).catch(fail) }, "Save with message…"),
    git.remote ? el("button", { onclick: () => syncNow().catch(fail) }, "Sync") : null,
    doc && isMarkdown(doc.path) ? el("button", { onclick: () => approvePage(doc.path).catch(fail) }, "Approve…") : null,
    inChange ? el("button", { class: "ghost", onclick: () => closeChange(project).catch(fail) }, "Close the change…") : null);
  const head = el("div", { class: "change-head" },
    el("b", {}, inChange ? project.replace("~", " · ") : project),
    git.repository ? el("span", { class: "chip branch" }, git.branch) : el("span", { class: "muted" }, "no history yet: it starts with the first save"),
    git.remote ? el("span", { class: "muted", title: git.remote }, git.upstream ? `↑ ${git.ahead} to send · ↓ ${git.behind} to bring in` : "not sent yet") : el("span", { class: "muted" }, "only here"),
    el("button", { class: "help-link", type: "button", onclick: () => openHelp(inChange ? "how-to/review" : "how-to/start-a-change") }, "How changes work"));
  const parts = [head, actions];
  parts.push(el("h4", { class: "section-title" }, `Edited since the last commit (${git.edited.length})`));
  parts.push(git.edited.length ? el("ul", { class: "edited" }, ...git.edited.map((f) => el("li", { title: f.state, onclick: () => openFile(f.path).catch(fail) },
    el("span", { class: "st " + f.state }, { added: "A", modified: "M", deleted: "D", renamed: "R", clash: "!" }[f.state] || "M"),
    el("span", {}, f.path.slice(project.length + 1)))))
    : el("p", { class: "muted" }, "Nothing: everything is committed. Edits are committed by themselves after a couple of quiet minutes."));
  const others = (git.changes || []).filter((c) => !inChange || c.name !== project);
  if (others.length) {
    parts.push(el("h4", { class: "section-title" }, "Open changes"));
    parts.push(el("div", {}, ...others.map((c) => el("button", { class: "hit", onclick: () => reveal(c.name).catch(fail) },
      el("div", {}, el("b", {}, c.title || c.name), c.review ? el("span", { class: "chip review" }, "In review") : null),
      el("div", { class: "muted" }, c.branch)))));
  }
  parts.push(el("h4", { class: "section-title" }, "Recent activity"));
  parts.push(git.recent.length ? el("ul", { class: "activity" }, ...git.recent.map((c) => el("li", {},
    el("b", {}, c.message), el("div", { class: "muted" }, `${c.author}, ${ago(c.time)} · ${c.commit}`))))
    : el("p", { class: "muted" }, "No commits yet."));
  box.replaceChildren(...parts);
}

function empty(title, text, ...buttons) {
  return el("div", { class: "empty" }, el("b", {}, title), el("div", {}, text), buttons.length ? el("div", { class: "change-actions", style: "justify-content:center" }, ...buttons) : null);
}

// --- help: the user guide in the pane ------------------------------------------------------------------------

let helpPage = null;
const helpHistory = [];

async function openHelp(name = null) {
  showSide("help");
  if (typeof showView === "function") showView("side");
  const box = $("#help");
  if (!name) return helpContents();
  box.replaceChildren(el("p", { class: "muted" }, "Opening the guide…"));
  let page;
  try { page = await api("GET", "/api/help/page" + q({ name })); }
  catch (error) { box.replaceChildren(empty("No guide here", error.message)); return; }
  if (helpPage && helpPage !== name) helpHistory.push(helpPage);
  helpPage = name;
  const body = el("div", { class: "help-body" });
  body.innerHTML = page.html;  // rendered by the server from the guide's Markdown, with any HTML in it left as text
  for (const link of body.querySelectorAll("a[href]")) {
    const href = link.getAttribute("href");
    if (/^[a-z]+:/i.test(href)) { link.target = "_blank"; link.rel = "noopener"; continue; }
    const [file, anchor] = href.split("#");
    if (!file.endsWith(".md")) { if (!file && anchor) continue; link.removeAttribute("href"); continue; }
    const target = resolveHelp(name, file);
    link.addEventListener("click", (e) => { e.preventDefault(); openHelp(target).catch(fail); });
  }
  box.replaceChildren(el("div", { class: "help-nav" },
    helpHistory.length ? el("button", { class: "small", onclick: () => { const back = helpHistory.pop(); helpPage = null; openHelp(back); } }, "← Back") : null,
    el("button", { class: "small", onclick: () => helpContents() }, "Contents"),
    el("span", { class: "muted" }, "The user guide of this techwright")), body);
  box.scrollTop = 0;
}

function resolveHelp(from, href) {
  const parts = from.split("/").slice(0, -1);
  for (const part of href.replace(/\.md$/, "").split("/")) {
    if (part === "..") parts.pop(); else if (part && part !== ".") parts.push(part);
  }
  return parts.join("/") || "index";
}

async function helpContents() {
  const box = $("#help");
  const found = await api("GET", "/api/help");
  helpPage = null;
  if (!found.available) {
    box.replaceChildren(empty("The guide is not installed", "This techwright was installed without its documentation. Hover over a button for what it does, or see the guide on GitHub."));
    return;
  }
  const sections = new Map();
  for (const page of found.pages) {
    if (!sections.has(page.section)) sections.set(page.section, []);
    sections.get(page.section).push(page);
  }
  box.replaceChildren(el("div", { class: "help-nav" }, el("b", {}, "The user guide"),
    el("button", { class: "small", onclick: () => showShortcuts() }, "Keyboard shortcuts")),
    el("p", { class: "muted" }, "Tutorials teach, how-to guides do one job, reference describes and explanation says why."),
    el("div", { class: "contents" }, ...[...sections].flatMap(([section, pages]) => [el("h3", {}, section),
      ...pages.map((p) => el("button", { onclick: () => openHelp(p.name).catch(fail) }, p.title))])));
}

// A ? link in each dialog, to the guide's page on what it does
const DIALOG_HELP = [
  [/^Start a change/, "how-to/start-a-change"], [/^Request review/, "how-to/review"], [/^Approve/, "how-to/approve-and-release"],
  [/^Save with message/, "explanation/versions-and-releases"], [/^Clone a project/, "how-to/import"],
  [/^New project/, "tutorials/first-space"], [/^Use a blueprint|^New page: /, "reference/blueprints"],
  [/^Close change/, "how-to/start-a-change"], [/^Comment|^Reply/, "how-to/review"], [/^Roles|^People/, "how-to/sign-in-and-roles"],
];
function addDialogHelp() {
  const title = $("#modal-title").textContent;
  const old = $("#modal-help");
  if (old) old.remove();
  const found = DIALOG_HELP.find(([pattern]) => pattern.test(title));
  if (!found) return;
  $(".modal-buttons").prepend(el("button", { type: "button", id: "modal-help", class: "ghost modal-help", title: "What this does, in the user guide",
    onclick: () => { $("#modal-cancel").click(); openHelp(found[1]).catch(fail); } }, "? Help"));
}
new MutationObserver(() => { if (!$("#modal").hidden) addDialogHelp(); }).observe($("#modal"), { attributes: true, attributeFilter: ["hidden"] });

// --- Find anything (Ctrl+K): pages and commands ------------------------------------------------------------------

function commands() {
  const doc = state.docs.get(state.active);
  const project = activeProject();
  const page = doc && isMarkdown(doc.path) ? doc.path : null;
  const list = [
    ["New project…", () => newProject()], ["Clone a project from Git…", () => cloneProject()], ["Add the example projects…", () => addExamples()],
    ["Help: the user guide", () => openHelp()], ["Keyboard shortcuts", () => showShortcuts()],
    [store.get("reading", false) ? "Show the editor" : "Read: hide the editor", () => setReading(!store.get("reading", false))], ["Light or dark", () => toggleTheme()],
    ["Diagrams: draw, edit and view", () => (location.href = "/diagrams")], ["The library of approved documents", () => (location.href = "/library")], ["Today's page", () => openToday()], ["Capture a note…", () => captureNote()],
    ["Search every page", () => { showSide("search"); $("#search-input").focus(); }], ["Open tasks", () => { showSide("tasks"); showTasks(); }],
  ];
  if (project) list.push([`Home of ${project}`, () => openHome(project)], ["Start a change…", () => startChange(project.split("~")[0])],
    ["Save with message…", () => checkpoint(project)], ["Sync with the remote", () => syncNow()], ["Lint the project", () => lint(project)],
    ["Edited files and history", () => { showSide("changes"); renderChanges(); }]);
  if (project && project.includes("~")) list.push(["Request review…", () => requestReview(project)], ["Close the change…", () => closeChange(project)]);
  if (page) {
    list.push(["Preview as document", () => setPreview("document")], ["Preview as slides", () => setPreview("deck")],
      ["Preview as poster", () => setPreview("poster")], ["Lint this page", () => lint(page)], ["This page's history", () => showHistory(page)],
      ["Approve this page…", () => approvePage(page)], ["Links to this page", () => { showSide("links"); showBacklinks(page); }],
      ["Show in the explorer", () => reveal(page)], ["Prose font on or off", () => toggleProse()]);
    for (const [kind, label] of Object.entries(info.convert || {})) list.push([`Convert to ${label}`, () => convert(page, kind)]);
  }
  return list.map(([title, run]) => ({ title, run, command: true }));
}

function findAnything() {
  const items = commands();
  const pages = api("GET", "/api/pages").then((found) => found.map((p) => ({ ...p, status: p.status })), () => []);
  return panel("Find anything", (body) => {
    const input = el("input", { type: "text", class: "picker-input", placeholder: "A page's title or path, or a command such as 'preview' or 'sync'", autocomplete: "off" });
    const list = el("div", { class: "picker-list" });
    let all = items, shown = [], chosen = 0;
    const render = () => {
      const words = input.value.toLowerCase().split(/\s+/).filter(Boolean);
      const match = (i) => words.every((w) => (i.title + " " + (i.path || "")).toLowerCase().includes(w));
      const query = words.join(" ");
      // How well a title matches: it starts with what was typed, a word of it does, or it is only in there somewhere
      const score = (i) => { const title = i.title.toLowerCase(), name = (i.path || "").toLowerCase().split("/").pop();
        return title.startsWith(query) || name.startsWith(query) ? 3 : (" " + title).includes(" " + words[0]) ? 2 : 1; };
      const cmds = all.filter((i) => i.command && match(i)).slice(0, 8), found = all.filter((i) => !i.command && match(i));
      shown = words.length
        ? [...found, ...cmds].map((item, at) => ({ item, at, s: score(item) })).sort((x, y) => y.s - x.s || x.at - y.at).map((x) => x.item)
        : [...found.slice(0, 20), ...cmds];  // pages before commands when the scores are even
      shown = shown.slice(0, 60);
      chosen = Math.min(chosen, Math.max(0, shown.length - 1));
      list.replaceChildren(...shown.map((item, i) => el("button", { type: "button", class: "picker-item" + (i === chosen ? " chosen" : ""), onclick: () => go(item) },
        el("span", { class: "kind" + (item.command ? " cmd" : "") }, item.command ? "command" : item.status || "page"),
        el("b", {}, item.title), item.path ? el("span", { class: "muted" }, " " + item.path) : null)));
      if (!shown.length) list.append(el("p", { class: "muted" }, "Nothing matches."));
      const at = list.children[chosen];
      if (at && at.scrollIntoView) at.scrollIntoView({ block: "nearest" });
    };
    const go = (item) => { $("#modal-ok").click(); Promise.resolve(item.command ? item.run() : openFile(item.path)).catch(fail); };
    input.addEventListener("input", () => { chosen = 0; render(); });
    input.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown") { chosen = Math.min(chosen + 1, shown.length - 1); render(); e.preventDefault(); }
      else if (e.key === "ArrowUp") { chosen = Math.max(chosen - 1, 0); render(); e.preventDefault(); }
      else if (e.key === "Enter") { e.preventDefault(); if (shown[chosen]) go(shown[chosen]); }
    });
    body.replaceChildren(input, list);
    input.focus();
    render();
    pages.then((found) => { all = [...items, ...found]; render(); });
  });
}
pagePicker = findAnything;  // Ctrl+K (wiki.js) opens it too

// --- keyboard shortcuts ----------------------------------------------------------------------------------------

const SHORTCUTS = [["Ctrl K", "Find anything: a page or a command"], ["Ctrl S", "Save now (it also saves by itself)"],
  ["Ctrl F", "Find and replace in the file"], ["F1", "The user guide"], ["?", "This list (outside the editor)"],
  ["Alt 1 … Alt 5", "Preview, Check, Changes, Find, Help"], ["Ctrl Space", "Complete a directive, variable or link"],
  ["Alt R", "Read: hide the editor, or show it again"], ["Alt ←", "Back to the page read before, when reading"],
  ["Escape", "Close a dialog or menu"], ["Middle-click a tab", "Close it"]];

function showShortcuts() {
  return panel("Keyboard shortcuts", (body) => body.replaceChildren(el("table", { class: "keys" },
    ...SHORTCUTS.map(([keys, what]) => el("tr", {}, el("td", {}, ...keys.split(" ").flatMap((k, i) => [i ? " " : null, el("kbd", { class: "key" }, k)])), el("td", {}, what))))));
}

document.addEventListener("keydown", (event) => {
  const typing = event.target.closest("input, textarea, select, .cm-editor, [contenteditable]");
  if (event.key === "F1") { event.preventDefault(); openHelp().catch(fail); }
  else if (event.key === "?" && !typing && $("#modal").hidden) { event.preventDefault(); showShortcuts(); }
  else if (event.altKey && /^[1-5]$/.test(event.key)) {
    event.preventDefault();
    document.querySelectorAll(".side-groups button")[Number(event.key) - 1].click();
  }
});

// --- the prose font -------------------------------------------------------------------------------------------

function toggleProse() {
  store.set("prose", !store.get("prose", true));
  host.classList.toggle("prose", store.get("prose", true) && !!state.active && isMarkdown(state.active));
  editor.refresh();
}

// --- the first run, and a project's home page -------------------------------------------------------------------------

function card(title, text, run, iconName) {
  return el("button", { class: "card", onclick: () => Promise.resolve(run()).catch(fail) },
    el("div", { class: "card-title" }, iconName ? svgIcon(iconName) : null, title), el("div", { class: "card-text" }, text));
}

function renderWelcome() {
  if (homeProject && state.projects.some((p) => p.name === homeProject)) return renderHome(homeProject).catch(fail);
  const box = $("#welcome");
  const start = el("div", { class: "cards" },
    card("Clone a repository", "Bring a Git repository in as a project, to edit and send changes back. Signed in with GitHub, it's reached as you.", () => cloneProject(), "change"),
    card("New project", "Start from nothing, or from a blueprint: Diátaxis, arc42, PARA, requirements or Johnny.Decimal.", () => newProject(), "project"),
    card("Add the examples", "techwright's own guide and architecture, a project that uses every feature, and posters.", () => addExamples(), "tutorial"),
    card("Read the guide", "Tutorials to learn, how-to guides for one job, reference and explanation. F1 opens it any time.", () => openHelp(), "explanation"));
  const projects = state.projects.filter((p) => !p.change);
  box.replaceChildren(el("h1", {}, projects.length ? "Welcome back" : "Welcome to techwright"),
    el("p", {}, projects.length ? "Open a project's home, or a file from the explorer." : "Docs as code, in the browser: write Markdown, preview it as you type, and build Word, PowerPoint, PDF, posters and a site. Every save is kept in Git."),
    projects.length ? el("div", { class: "cards" }, ...projects.map((p) => card(p.name, (p.branch ? `On ${p.branch}` : "No history yet") + (p.remote ? ", with a remote" : ", only here") + (p.config ? " · builds as a whole" : ""), () => openHome(p.name), "project"))) : null,
    el("h4", { class: "section-title" }, projects.length ? "Or" : "Start here"), start,
    el("p", { class: "muted" }, "Right-click, or ⋯ on, a project, folder or file for everything you can do with it. Ctrl K finds any page or command."));
}

async function openHome(project) {
  homeProject = project;
  store.set("home", project);
  state.active = null;
  store.set("active", null);
  renderTabs();
  showActive();
  showView("edit");
}

async function renderHome(project) {
  const box = $("#welcome");
  const found = await api("GET", "/api/overview" + q({ project })).catch(() => null);
  if (homeProject !== project || state.active) return;
  const info = state.projects.find((p) => p.name === project) || {};
  const spaces = (found ? found.spaces : []).filter((s) => s.pages || s.blueprint);
  const spaceCard = (s) => {
    const total = Math.max(1, s.pages), st = s.statuses || {};
    const count = (re) => Object.entries(st).filter(([k]) => re.test(k)).reduce((n, [, v]) => n + v, 0);
    const approved = count(/approved|released|issued/), review = count(/review/), draft = count(/draft/);
    return el("button", { class: "card space", style: `--space: ${spaceColour(s.folder)}`, onclick: () => reveal(s.folder).catch(fail) },
      el("div", { class: "card-title" }, s.folder === project ? "The whole project" : s.folder.slice(project.length + 1),
        s.blueprint ? el("span", { class: "bp", style: `--space: ${spaceColour(s.folder)}` }, s.blueprint.title) : null),
      el("div", { class: "card-text" }, `${s.pages} page(s)` + (approved ? ` · ${approved} approved` : "") + (review ? ` · ${review} in review` : "") + ` · you are ${s.role}`),
      el("div", { class: "bar" }, el("span", { class: "approved", style: `width:${(100 * approved) / total}%` }),
        el("span", { class: "review", style: `width:${(100 * review) / total}%` }), el("span", { class: "draft", style: `width:${(100 * draft) / total}%` })));
  };
  const recent = git && git.project === project ? git.recent : [];
  const changesList = git && git.project === project ? git.changes : [];
  box.replaceChildren(el("div", { class: "home" },
    el("h1", {}, project.replace("~", " · ")),
    el("p", { class: "muted" }, (info.branch ? `On ${info.branch}` : "No history yet") + (info.remote ? ", with a remote" : ", only here") + (info.config ? " · has a techwright.yml, so it builds as a whole" : "")),
    el("div", { class: "change-actions" },
      info.config ? el("button", { class: "primary", onclick: () => build(project).catch(fail) }, "Build everything") : null,
      el("button", { onclick: () => startChange(project.split("~")[0]).catch(fail) }, "Start a change…"),
      el("button", { onclick: () => lint(project).catch(fail) }, "Lint"),
      el("button", { onclick: () => reveal(project).catch(fail) }, "Show files"),
      el("button", { class: "help-link", onclick: () => openHelp("tutorials/first-space").catch(fail) }, "How spaces work")),
    el("h4", { class: "section-title" }, "Spaces"),
    spaces.length ? el("div", { class: "cards" }, ...spaces.map(spaceCard))
      : empty("No pages yet", "Right-click the project and choose Use a blueprint, or New file, to begin."),
    el("div", { class: "lists" },
      el("div", {}, el("h4", { class: "section-title" }, "Recent changes"),
        recent.length ? el("ul", { class: "activity" }, ...recent.map((c) => el("li", {}, el("b", {}, c.message), el("div", { class: "muted" }, `${c.author}, ${ago(c.time)}`))))
          : el("p", { class: "muted" }, "No commits yet.")),
      el("div", {}, el("h4", { class: "section-title" }, "Open changes and reviews"),
        changesList.length ? el("div", {}, ...changesList.map((c) => el("button", { class: "hit", onclick: () => reveal(c.name).catch(fail) },
          el("b", {}, c.title || c.name), c.review ? el("span", { class: "chip review" }, "In review") : null, el("div", { class: "muted" }, c.branch))))
          : el("p", { class: "muted" }, "None open. Start a change to edit on a branch of its own.")),
      el("div", {}, el("h4", { class: "section-title" }, "Reviews overdue"),
        found && found.overdue.length ? el("div", {}, ...found.overdue.map((p) => el("button", { class: "hit overdue", onclick: () => openFile(p.path).catch(fail) },
          el("b", {}, p.title), el("div", { class: "muted" }, `due ${p.due} · ${p.path}`))))
          : el("p", { class: "muted" }, "None.")),
      el("div", {}, el("h4", { class: "section-title" }, "Tasks due this week"),
        found && found.tasks.length ? el("div", {}, ...found.tasks.map((t) => el("button", { class: "hit", onclick: () => openFile(t.path, t.line).catch(fail) },
          el("div", {}, "☐ " + t.text), el("div", { class: "muted" }, `${t.due} · ${t.path}`))))
          : el("p", { class: "muted" }, "None.")))));
}

// --- start -----------------------------------------------------------------------------------------------------

$("#find-anything").addEventListener("click", () => findAnything().catch(fail));
$("#help-button").addEventListener("click", () => openHelp().catch(fail));
$("#sb-sync").addEventListener("click", () => syncNow().catch(fail).finally(() => renderStatus()));
$("#sb-lint").addEventListener("click", () => state.active && lint(state.active).catch(fail));
$("#sb-keys").addEventListener("click", () => showShortcuts());
document.querySelector('.side-tabs button[data-side="changes"]').addEventListener("click", () => { renderChanges(); refreshGit().catch(() => {}); });
document.querySelector('.side-tabs button[data-side="help"]').addEventListener("click", () => { if (!$("#help").children.length) helpContents().catch(fail); });
for (const [id, name] of [["add-examples", "tutorial"], ["new-project", null], ["clone-project", "change"], ["go-to-page", null], ["refresh", null]]) {
  if (name) $("#" + id).replaceChildren(svgIcon(name));
}
setInterval(renderStatus, 30000);  // "committed 3 min ago" moves on

// --- a picture or diagram of the preview, over the whole window -------------------------------------------------

function zoomPicture(data) {
  let src = null;
  if (typeof data.svg === "string" && data.svg.startsWith("<svg")) {
    src = URL.createObjectURL(new Blob([data.svg], { type: "image/svg+xml" }));  // a picture: nothing in it runs
  } else if (typeof data.src === "string") {
    try {
      const url = new URL(data.src, location.href);
      if (url.protocol === "data:" ? /^data:image\//.test(data.src) : url.origin === location.origin) src = url.href;
    } catch { /* not an address */ }
  }
  if (!src) return;
  closeZoom();
  const img = el("img", { class: "zoom-img", src, alt: data.title || "", draggable: "false" });
  let scale = 1, x = 0, y = 0, fitScale = 1;
  const stage = el("div", { class: "zoom-stage" }, img);
  const level = el("span", { class: "zoom-level" });
  const apply = () => { img.style.transform = `translate(${x}px, ${y}px) scale(${scale})`; level.textContent = Math.round(scale * 100) + "%"; };
  const fit = () => {
    const w = img.naturalWidth || 800, h = img.naturalHeight || 600, box = stage.getBoundingClientRect();
    fitScale = Math.min((box.width - 40) / w, (box.height - 40) / h);
    scale = fitScale; x = (box.width - w * scale) / 2; y = (box.height - h * scale) / 2; apply();
  };
  const zoomAt = (factor, cx, cy) => {
    const next = Math.min(20, Math.max(0.05, scale * factor));
    x = cx - ((cx - x) * next) / scale; y = cy - ((cy - y) * next) / scale; scale = next; apply();
  };
  const centre = () => { const b = stage.getBoundingClientRect(); return [b.width / 2, b.height / 2]; };
  const actual = () => { const [cx, cy] = centre(); zoomAt(1 / scale, cx, cy); };
  const button = (text, title, run) => el("button", { class: "ghost", title, onclick: (e) => { e.stopPropagation(); run(); } }, text);
  const box = el("div", { class: "zoom", id: "zoom", role: "dialog", tabindex: "-1", "aria-label": data.title || "Picture" },
    el("div", { class: "zoom-bar" }, el("span", { class: "zoom-title" }, data.title || "Picture"), el("span", { class: "spacer" }), level,
      button("−", "Zoom out (−)", () => zoomAt(1 / 1.25, ...centre())), button("+", "Zoom in (+)", () => zoomAt(1.25, ...centre())),
      button("Fit", "Fit the window (0)", fit), button("100%", "Actual size (1)", actual),
      button("Open in a tab", "Open it in a new tab", () => window.open(src, "_blank", "noopener")),
      button("✕", "Close (Esc)", closeZoom)),
    stage);
  stage.addEventListener("wheel", (e) => { e.preventDefault(); const b = stage.getBoundingClientRect(); zoomAt(e.deltaY < 0 ? 1.15 : 1 / 1.15, e.clientX - b.left, e.clientY - b.top); }, { passive: false });
  let drag = null, moved = false, pinch = null;
  const fingers = new Map();  // two on a touch screen: pinched to zoom
  const spread = () => { const [a, b] = [...fingers.values()]; return Math.hypot(a.x - b.x, a.y - b.y); };
  stage.addEventListener("pointerdown", (e) => {
    fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    stage.setPointerCapture(e.pointerId);
    if (fingers.size === 2) { pinch = spread(); drag = null; moved = true; return; }
    drag = { x: e.clientX - x, y: e.clientY - y }; moved = false; stage.classList.add("dragging");
  });
  stage.addEventListener("pointermove", (e) => {
    if (fingers.has(e.pointerId)) fingers.set(e.pointerId, { x: e.clientX, y: e.clientY });
    if (pinch && fingers.size === 2) {
      const [a, b] = [...fingers.values()], box = stage.getBoundingClientRect(), now = spread();
      zoomAt(now / pinch, (a.x + b.x) / 2 - box.left, (a.y + b.y) / 2 - box.top); pinch = now; return;
    }
    if (!drag) return; moved = true; x = e.clientX - drag.x; y = e.clientY - drag.y; apply();
  });
  const lift = (e) => {
    fingers.delete(e.pointerId);
    if (fingers.size < 2) pinch = null;
    if (fingers.size) return;
    drag = null; stage.classList.remove("dragging"); if (!moved && e.type === "pointerup" && e.target === stage) closeZoom();
  };
  stage.addEventListener("pointerup", lift);
  stage.addEventListener("pointercancel", lift);
  stage.addEventListener("dblclick", () => (Math.abs(scale - fitScale) < 0.01 ? actual() : fit()));
  box.zoomKeys = (e) => {
    if (e.key === "Escape") closeZoom();
    else if (e.key === "+" || e.key === "=") zoomAt(1.25, ...centre());
    else if (e.key === "-") zoomAt(1 / 1.25, ...centre());
    else if (e.key === "0") fit();
    else if (e.key === "1") actual();
    else return;
    e.preventDefault(); e.stopPropagation();
  };
  document.addEventListener("keydown", box.zoomKeys, true);
  box.blob = src.startsWith("blob:") ? src : null;
  document.body.append(box);
  box.focus();  // the click was in the preview's frame: the keys come here now
  if (img.complete) fit(); else img.addEventListener("load", fit, { once: true });
  addEventListener("resize", fit);
  box.refit = fit;
}

function closeZoom() {
  const box = $("#zoom");
  if (!box) return;
  document.removeEventListener("keydown", box.zoomKeys, true);
  removeEventListener("resize", box.refit);
  if (box.blob) setTimeout(() => URL.revokeObjectURL(box.blob), 60000);  // a tab opened from it keeps it a while
  box.remove();
}

window.addEventListener("message", (event) => {
  if (event.source !== $("#preview-frame").contentWindow || !event.data || typeof event.data.techwrightZoom !== "object") return;
  zoomPicture(event.data.techwrightZoom);
});

// --- reading: the preview alone, as a viewer of the pages, whose links open the pages they name --------------------

function setReading(on) {
  store.set("reading", on);
  $("#layout").classList.toggle("reading", on);
  renderReading();
  if (state.active) showActive();
  else $("#layout").classList.toggle("reading", false);
}

function renderReading() {
  const on = store.get("reading", false);
  $("#reading-toggle").textContent = on ? "Edit" : "Read";
  $("#reading-toggle").title = on ? "Show the editor again (Alt+R)" : "Hide the editor: read the pages, following their links (Alt+R)";
  $("#reading-toggle").classList.toggle("on", on);
  $("#reading-back").hidden = !on || !readTrail.some((path) => path !== state.active);
}

const readTrail = store.get("read-trail", []);  // the pages read before this one, for Back; kept over a reload
function keepTrail() { readTrail.splice(0, Math.max(0, readTrail.length - 30)); store.set("read-trail", readTrail); }

/** A link in the preview of ``from``: the page it names is opened, and previewed as ``from`` was. */
async function followLink(from, href) {
  const [address, anchor] = href.split("#");
  let path = decodeURIComponent(address.split("?")[0]);
  if (!path) return;
  const parts = path.startsWith("/") ? [from.split("/")[0]] : from.split("/").slice(0, -1);
  for (const part of path.replace(/^\/+/, "").split("/")) {
    if (part === "..") { if (parts.length > 1) parts.pop(); } else if (part && part !== ".") parts.push(part);
  }
  path = parts.join("/");
  if (/\.html?$/i.test(path) && !isMarkdown(path)) {  // a page built from Markdown links to its .html
    const source = path.replace(/\.html?$/i, ".md");
    try { await api("GET", "/api/file" + q({ path: source })); path = source; } catch { /* not one of ours */ }
  }
  const kind = $("#preview-kind").value;
  if (isMarkdown(path) && kind && kind !== "c4" && !store.get("preview:" + path)) store.set("preview:" + path, kind);
  const leaving = state.docs.get(from), opened = !state.docs.has(path);
  const pushed = readTrail[readTrail.length - 1] !== from;
  if (pushed) readTrail.push(from);
  if (anchor) preview.heading = { path, id: anchor };  // the preview opens at the heading
  await openFile(path, null, anchor ? decodeURIComponent(anchor).replace(/-/g, " ") : null);  // the editor too, when the words match
  if (state.active !== path) { if (pushed) readTrail.pop(); return; }  // it did not open
  keepTrail();
  if (opened) state.docs.get(path).byLink = true;
  // Clicking through pages leaves no trail of tabs: a page opened by a link closes again when left, if unchanged
  if (leaving && leaving.byLink && !leaving.dirty && from !== path) await closeDoc(from, true);
  renderReading();
}

async function readBack() {
  let path = readTrail.pop();
  while (path && path === state.active) path = readTrail.pop();  // never "back" to the page shown
  keepTrail();
  if (!path) return renderReading();
  const leaving = state.docs.get(state.active);
  await openFile(path);
  if (leaving && leaving.byLink && !leaving.dirty && leaving.path !== path) await closeDoc(leaving.path, true);
  renderReading();
}

$("#reading-toggle").addEventListener("click", () => setReading(!store.get("reading", false)));
$("#reading-back").addEventListener("click", () => readBack().catch(fail));
document.addEventListener("keydown", (event) => {
  if (event.altKey && !event.ctrlKey && (event.key === "r" || event.key === "R")) { event.preventDefault(); setReading(!store.get("reading", false)); }
  else if (event.altKey && event.key === "ArrowLeft" && store.get("reading", false) && readTrail.length) { event.preventDefault(); readBack().catch(fail); }
});
renderReading();

// --- the writing toolbar, and lint as you type -------------------------------------------------------------------

const WRITE_ICONS = {
  link: "M6.5 9.5l3-3M7 4.5l1-1a2.5 2.5 0 0 1 3.5 3.5l-1 1M9 11.5l-1 1A2.5 2.5 0 0 1 4.5 9l1-1",
  image: "M2 3h12v10H2zM2 11l3.5-3.5L8 10l2-2 4 4M10.5 6.5h.01",
  bullet: "M6 4h8M6 8h8M6 12h8M2.5 4h.01M2.5 8h.01M2.5 12h.01",
  numbered: "M6.5 4h7.5M6.5 8h7.5M6.5 12h7.5M2 2.5h1v3M2 7h2l-2 2.5h2M2 11h2v3H2M2.5 12.5H4",
  task: "M2 2.5h4v4H2zM2 9.5h4v4H2zM3 4.5l1 1 1.5-2M8.5 4.5H14M8.5 11.5H14",
  quote: "M3 4.5v7M6.5 5h7.5M6.5 8h7.5M6.5 11h5",
  codeblock: "M5.5 4.5 2 8l3.5 3.5M10.5 4.5 14 8l-3.5 3.5M9 3l-2 10",
  table: "M2 3h12v10H2zM2 6.5h12M2 9.75h12M6 3v10M10 3v10",
  rule: "M2 8h12",
};
// [kind, label or icon, title]; null separates groups
const WRITE_TOOLS = [
  ["heading", "H", "Heading: each click a level smaller, then plain text"], null,
  ["bold", "B", "Bold (Ctrl+B)"], ["italic", "I", "Italic (Ctrl+I)"], ["strike", "S", "Struck through"], ["code", "‹›", "Code in a line"], null,
  ["link", "@link", "Link (Ctrl+Shift+K): to a page, a heading or a site"], ["image", "@image", "Picture: or paste or drop one in"], null,
  ["bullet", "@bullet", "Bulleted list"], ["numbered", "@numbered", "Numbered list"], ["task", "@task", "Task list"], ["quote", "@quote", "Quote"], null,
  ["codeblock", "@codeblock", "Code block"], ["table", "@table", "Table"], ["rule", "@rule", "Line across"],
];

function writeIcon(name) {
  const svg = svgIcon("file");
  svg.querySelector("path").setAttribute("d", WRITE_ICONS[name]);
  return svg;
}

function renderWriteBar() {
  const bar = $("#write-bar");
  const doc = state.docs.get(state.active);
  bar.hidden = !(doc && doc.kind === "text" && isMarkdown(doc.path));
  if (bar.hidden || bar.childElementCount) return renderIssueCount();
  bar.append(el("div", { class: "write-tools" }, ...WRITE_TOOLS.map((tool) => {
    if (!tool) return el("span", { class: "write-sep" });
    const [kind, label, title] = tool;
    return el("button", { type: "button", class: "write-tool w-" + kind, title, "aria-label": title,
      onmousedown: (e) => e.preventDefault(),  // the editor keeps its selection
      onclick: () => editor.format(kind) }, label.startsWith("@") ? writeIcon(label.slice(1)) : label);
  })),
  el("button", { type: "button", class: "write-issues", id: "write-issues", onclick: () => nextIssue() }),
  el("label", { class: "check write-check", title: "Check the page as you type, with techwright's own rules; Lint runs Vale too" },
    el("input", { type: "checkbox", id: "lint-typing", checked: store.get("lint-typing", true),
      onchange: (e) => { store.set("lint-typing", e.target.checked); typed(0); } }), el("span", { class: "write-check-words" }, " Check as I type")));
  renderIssueCount();
}

let typedTimer = null, typedIssues = [], typedAt = 0;
/** Lint the shown page a moment after the last change (``wait`` ms), and show what it finds in the editor. */
function typed(wait = 900) {
  clearTimeout(typedTimer);
  const doc = state.docs.get(state.active);
  if (!doc || doc.kind !== "text" || !isMarkdown(doc.path) || !store.get("lint-typing", true)) {
    typedIssues = [];
    if (editor) editor.setIssues([]);
    return renderIssueCount();
  }
  typedTimer = setTimeout(async () => {
    const path = doc.path, text = editor.getValue();
    if (state.active !== path) return;
    try {
      const found = await api("POST", "/api/lint/text", { path, text });
      if (state.active !== path || editor.getValue() !== text) return;  // typed on since: the next run shows it
      typedIssues = found.issues || [];
      editor.setIssues(typedIssues);
      typedAt = 0;
      renderIssueCount();
    } catch { /* the server is away: the last issues stay */ }
  }, wait);
}

function renderIssueCount() {
  const button = $("#write-issues");
  if (!button) return;
  const on = store.get("lint-typing", true);
  const count = (severity) => typedIssues.filter((i) => i.severity === severity).length;
  const serious = count("error") + count("warning"), notes = count("info");
  button.hidden = !on;
  button.className = "write-issues" + (serious ? " has" : notes ? " notes" : " clean");
  button.textContent = !typedIssues.length ? "✓ No issues" : `${serious ? serious + " to fix" : ""}${serious && notes ? ", " : ""}${notes ? notes + (notes === 1 ? " note" : " notes") : ""}`;
  button.title = typedIssues.length ? "Go to the next issue" : "techwright's own rules find nothing here";
  const phone = $("#phone-issues");  // the phone's Write button shows how many there are to fix
  phone.hidden = !on || !serious; phone.textContent = serious;
}

function nextIssue() {
  if (!typedIssues.length) return;
  const issue = typedIssues[typedAt % typedIssues.length];
  typedAt += 1;
  editor.jumpTo(issue.line);
  toast(`${issue.message}${issue.suggestion ? " → " + issue.suggestion : ""}`);
}

// --- the keyboard in toolbars and menus ---------------------------------------------------------------------------

// The writing toolbar is one stop for Tab; the arrow keys, Home and End move along it
$("#write-bar").addEventListener("keydown", (event) => {
  const tools = [...$("#write-bar").querySelectorAll(".write-tool")];
  const at = tools.indexOf(document.activeElement);
  if (at < 0) return;
  const to = { ArrowRight: at + 1, ArrowLeft: at - 1, Home: 0, End: tools.length - 1 }[event.key];
  if (to === undefined) return;
  event.preventDefault();
  const next = tools[(to + tools.length) % tools.length];
  tools.forEach((tool) => tool.tabIndex = tool === next ? 0 : -1);
  next.focus();
});
new MutationObserver(() => $("#write-bar").querySelectorAll(".write-tool").forEach((tool, i) => {
  if (!tool.dataset.roving) { tool.dataset.roving = "1"; tool.tabIndex = i ? -1 : 0; }
})).observe($("#write-bar"), { childList: true, subtree: true });

// A menu opened from the keyboard: focus goes to its first item, the arrows move, Escape closes it and goes back
document.addEventListener("keydown", (event) => {
  const menu = document.activeElement && document.activeElement.closest(".menu");
  if (!menu || menu.hidden) return;
  const items = [...menu.querySelectorAll("button:not([hidden]):not(:disabled), input")];
  const at = items.indexOf(document.activeElement);
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    event.preventDefault();
    items[(at + (event.key === "ArrowDown" ? 1 : -1) + items.length) % items.length].focus();
  } else if (event.key === "Escape") {
    event.preventDefault();
    event.stopPropagation();
    menu.hidden = true;
    const opener = menu.parentElement.querySelector(":scope > button");
    if (opener) opener.focus();
  }
}, true);  // before the page's own Escape, which closes the menu and loses the focus
for (const id of ["more-button", "convert-button"]) {
  $("#" + id).addEventListener("keydown", (event) => {
    if (event.key !== "Enter" && event.key !== " " && event.key !== "ArrowDown") return;
    event.preventDefault();
    $("#" + id).click();
    const menu = $("#" + id).parentElement.querySelector(".menu");
    if (!menu.hidden) { const first = menu.querySelector("button:not([hidden]):not(:disabled), input"); if (first) first.focus(); }
  });
}
