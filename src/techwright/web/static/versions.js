/* techwright web: Git on the page. Changes, Save with message, a file's history and restore, and files pasted
 * or dropped into the editor. It uses app.js's helpers ($, el, api, dialog, toast, fail, state, openFile ...).
 */
"use strict";

// --- changes -------------------------------------------------------------------------------------

async function startChange(project) {
  const info = await api("GET", "/api/spaces" + q({ project }));
  const spaces = info.spaces.filter((s) => ["author", "reviewer", "approver", "admin"].includes(s.role));
  if (!spaces.length) return toast(`You cannot change anything in ${project}`, true);
  const fields = [{ name: "title", label: "What the change is, such as 'pump limits'" }];
  if (spaces.length > 1) {
    fields.push({ name: "space", type: "select", label: "In the space", value: spaces[0].id,
      options: spaces.map((s) => [s.id, s.id === project ? `${project} (the whole project)` : `${s.id} (${s.folder})`]) });
  }
  const r = await dialog(`Start a change in ${project}`, [
    { type: "text-only", label: "A change is a branch of its own. Everyone who opens it edits the same files, and main is left as it is." },
    ...fields,
  ], "Start");
  if (!r || !r.title) return;
  const change = await api("POST", "/api/changes", { project, title: r.title, space: r.space || spaces[0].id });
  state.open.add(change.name); store.set("open", [...state.open]);
  await loadProjects();
  toast(`Started ${change.branch}`);
}

async function closeChange(name) {
  const ok = await confirmBox("Close change", `Close ${name}? What is in it is committed and kept on its branch; only its folder here goes.`, "Close");
  if (!ok) return;
  for (const path of [...state.docs.keys()]) if (projectOf(path) === name) await closeDoc(path);
  await api("DELETE", "/api/changes/" + encodeURIComponent(name));
  await loadProjects();
}

async function checkpoint(path) {
  const r = await dialog("Save with message", [
    { type: "text-only", label: "Everything changed so far is committed now, with this message, as a checkpoint in the history." },
    { name: "message", label: "Message", placeholder: "Ready for review" },
  ], "Save");
  if (!r || !r.message) return;
  for (const doc of state.docs.values()) if (doc.dirty && projectOf(doc.path) === projectOf(path)) await saveDoc(doc);
  await api("POST", "/api/commit", { path, message: r.message });
  toast("Saved: " + r.message);
  if (state.active && $("[data-body=history]") && !$("[data-body=history]").hidden) showHistory(state.active);
}

async function cloneProject() {
  const r = await dialog("Clone a project", [
    { type: "text-only", label: "A Git repository becomes a project. A GitHub repository is reached as you, when you signed in with GitHub." },
    { name: "url", label: "Address", placeholder: "https://github.com/acme/pump.git" },
    { name: "name", label: "Project name" },
    { name: "sparse", type: "check", label: "Only the folders its techwright.yml names under spaces: (for a large code repository)" },
  ], "Clone");
  if (!r || !r.url) return;
  const name = r.name || (r.url.replace(/\.git$/, "").split(/[/:]/).pop() || "project");
  const job = await api("POST", "/api/clone", { url: r.url, name, sparse: r.sparse });
  watchJob(job.id, true);
  toast(`Cloning ${name}; it shows here when it is done`);
}

// --- a file's history ------------------------------------------------------------------------------

async function showHistory(path) {
  showSide("history");
  if (typeof showView === "function") showView("side");
  const box = $("#history");
  box.replaceChildren(el("p", { class: "muted" }, "Reading the history of " + path + "…"));
  const entries = await api("GET", "/api/history" + q({ path }));
  const when = (t) => new Date(t * 1000).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
  const sections = (entry) => entry.sections.map((s) => {
    const name = (s.new || s.old).section;
    return el("li", { class: "section " + s.kind }, `${s.kind} ${name}` + (s.words_added || s.words_removed ? ` (+${s.words_added} / −${s.words_removed} words)` : ""));
  });
  box.replaceChildren(
    el("div", { class: "history-head" }, el("b", {}, path), el("span", { class: "muted" }, ` ${entries.length} version(s)`)),
    ...(entries.length ? entries.map((entry, index) => el("div", { class: "version" + (entry.checkpoint ? " checkpoint" : "") },
      el("div", {}, el("b", {}, entry.message), entry.checkpoint ? el("span", { class: "tag" }, "checkpoint") : null),
      el("div", { class: "muted" }, `${entry.author}, ${when(entry.time)}`),
      entry.sections.length ? el("ul", {}, ...sections(entry)) : null,
      el("div", { class: "actions" },
        el("button", { class: "small", onclick: () => viewVersion(path, entry).catch(fail) }, "View"),
        isModel(path) ? el("button", { class: "small", title: "Elements, relationships and views added, removed or changed in this version",
          onclick: () => showModelChanges(path, entry).catch(fail) }, "Model changes") : null,
        index ? el("button", { class: "small", onclick: () => restoreVersion(path, entry).catch(fail) }, "Restore") : null)))
      : [el("p", { class: "muted" }, "No history yet: it starts with the first commit, a couple of minutes after a save.")]),
  );
}

async function viewVersion(path, entry) {
  const data = await api("GET", "/api/version" + q({ path, commit: entry.commit }));
  await panel(`${baseName(path)} at "${entry.message}"`, (body) => body.replaceChildren(el("pre", { class: "version-text" }, data.text)));
}

async function restoreVersion(path, entry) {
  const ok = await confirmBox("Restore", `Put ${baseName(path)} back as it was at "${entry.message}"? This is saved as a new change; nothing in the history is lost.`, "Restore");
  if (!ok) return;
  const doc = state.docs.get(path);
  if (doc && doc.dirty) await saveDoc(doc);
  await api("POST", "/api/restore", { path, commit: entry.commit });
  if (doc && !doc.live) { const data = await api("GET", "/api/file" + q({ path })); doc.editorDoc.setValue(data.text); doc.text = data.text; doc.modified = data.modified; }
  toast("Restored");
  showHistory(path);
}

// --- files pasted or dropped into the editor --------------------------------------------------------

async function attachFiles(files, at) {
  const page = state.active;
  if (!page) return;
  const links = [];
  for (const file of files) {
    const form = new FormData();
    form.append("page", page);
    form.append("file", file);
    const result = await api("POST", "/api/attach", form);
    links.push((file.type.startsWith("image/") ? "!" : "") + `[${file.name.replace(/\.[^.]*$/, "")}](${result.link})`);
  }
  editor.insert(links.join("\n\n"), at);
  refreshProject(page);
}

// --- start -------------------------------------------------------------------------------------------

$("#clone-project").addEventListener("click", () => cloneProject().catch(fail));
$("#history-file").addEventListener("click", () => state.active && showHistory(state.active).catch(fail));
addEventListener("pagehide", () => navigator.sendBeacon("/api/leave"));  // commit what you edited when you leave
