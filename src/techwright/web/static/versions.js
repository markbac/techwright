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

// --- document control: approve ---------------------------------------------------------------------

async function approvePage(path) {
  const doc = state.docs.get(path);
  if (doc && doc.dirty) await saveDoc(doc);
  const plan = await api("GET", "/api/approval" + q({ path }));
  const lines = [
    `${plan.number || "No document number"}: ${plan.title}`,
    plan.last ? `Last release ${plan.last.version} on ${plan.last.date}, approved by ${plan.last.approver}.` : "No release yet: this is the first.",
    ...plan.reasons.map((r) => "  " + r),
  ];
  if (plan.problems.length) {
    return dialog("Approve", [{ type: "text-only", label: [...lines, "", "It cannot be approved:", ...plan.problems.map((p) => "• " + p)].join("\n") }], "Close");
  }
  if (!plan.may_approve) return toast(`Approving ${plan.number} needs the approver role in ${plan.space}`, true);
  const fields = [{ type: "text-only", label: lines.join("\n") }];
  if (plan.last) {
    fields.push({ name: "level", type: "select", label: `Version (suggested: ${plan.suggested})`, value: plan.how === "front matter" ? "" : plan.suggested,
      options: [...(plan.how === "front matter" ? [["", `${plan.version} (set in the front matter)`]] : []),
        ...["patch", "minor", "major"].map((l) => [l, `${l.toUpperCase()}: ${bumped(plan.last.version, l)}`])] });
  } else {
    fields.push({ type: "text-only", label: `It is released as version ${plan.version}.` });
  }
  fields.push({ name: "applies_to", label: "Applies to (the code version)", value: plan.applies_to || "" },
    { name: "note", label: "Note (optional)" });
  if (projectOf(path).includes("~")) fields.push({ type: "text-only", label: "The change is merged into the project's branch first." });
  const r = await dialog(`Approve ${plan.number}`, fields, "Approve");
  if (!r) return;
  const done = await api("POST", "/api/approve", { path, level: r.level || null, applies_to: r.applies_to || null, note: r.note || "" });
  toast(`Approved ${done.tag}${done.merged ? `, merged ${done.merged}` : ""}${done.pushed ? ", pushed" : ""}${done.freeze ? "; its files are being frozen" : ""}`);
  await loadProjects();
  if (!$("[data-body=review]").hidden) showReview(path).catch(fail);
}

function bumped(version, level) {
  const [a, b, c] = version.split(".").map(Number);
  return level === "major" ? `${a + 1}.0.0` : level === "minor" ? `${a}.${b + 1}.0` : `${a}.${b}.${c + 1}`;
}

// --- review: comments against the sections of a change's pages ------------------------------------

async function requestReview(path) {
  const r = await dialog("Request review", [
    { type: "text-only", label: "On GitHub this opens the change's pull request. Elsewhere it starts a review file in the change's branch. Reviewers are told." },
    { name: "title", label: "Title", value: baseName(projectOf(path)).split("~").pop().replace(/-/g, " ") },
  ], "Request");
  if (!r) return;
  const done = await api("POST", "/api/review", { path, title: r.title });
  toast(done.kind === "github" ? `Pull request #${done.number} is open` : "Review requested");
  if (state.active) showReview(state.active);
}

async function showReview(path) {
  const box = $("#review");
  if (!path || !projectOf(path).includes("~")) {
    box.replaceChildren(el("p", { class: "muted" }, "Review is of a change: open a page of a change to see its comments."));
    return;
  }
  const info = await api("GET", "/api/review" + q({ path }));
  const when = (t) => (t ? new Date(t).toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" }) : "");
  const head = el("div", { class: "history-head" }, el("b", {}, info.branch),
    el("span", { class: "muted" }, info.requested ? (info.kind === "github" ? ` pull request #${info.number}` : " in review") : " not in review yet"));
  const actions = el("div", { class: "actions" },
    info.requested ? el("button", { class: "small", onclick: () => commentOn(path).catch(fail) }, "Comment on the selection…")
      : el("button", { class: "small", onclick: () => requestReview(path).catch(fail) }, "Request review…"),
    info.url ? el("a", { href: info.url, target: "_blank", rel: "noopener" }, "Open on GitHub") : null,
    el("button", { class: "small", onclick: () => approvePage(path).catch(fail) }, "Approve…"));
  const items = info.comments.map((c) => el("div", { class: "version comment" + (c.resolved ? " resolved" : "") },
    el("div", {}, el("b", {}, c.section), c.resolved ? el("span", { class: "tag" }, "resolved") : null),
    c.quote ? el("blockquote", {}, c.quote) : null,
    el("div", {}, c.text),
    el("div", { class: "muted" }, `${c.author}, ${when(c.time)}`),
    ...c.replies.map((r) => el("div", { class: "reply" }, el("div", {}, r.text), el("div", { class: "muted" }, `${r.author}, ${when(r.time)}`))),
    el("div", { class: "actions" },
      c.line ? el("button", { class: "small", onclick: () => jumpTo(c.line) }, `Line ${c.line}`) : el("span", { class: "muted" }, "its text is gone"),
      el("button", { class: "small", onclick: () => replyTo(path, c).catch(fail) }, "Reply…"),
      el("button", { class: "small", onclick: () => api("POST", "/api/review/resolve", { path, comment: c.id, resolved: !c.resolved }).then(() => showReview(path)).catch(fail) },
        c.resolved ? "Open again" : "Resolve"))));
  box.replaceChildren(head, actions, ...(items.length ? items : [el("p", { class: "muted" }, info.requested ? "No comments on this page." : "")]));
}

async function commentOn(path) {
  const quote = String(window.getSelection() || "").trim().slice(0, 500);
  const r = await dialog("Comment", [
    { type: "text-only", label: quote ? `On: “${quote.slice(0, 160)}${quote.length > 160 ? "…" : ""}”` : "Select text in the page first to comment on it; without a selection the comment is on the page." },
    { name: "text", label: "Comment" },
  ], "Comment");
  if (!r || !r.text) return;
  await api("POST", "/api/review/comment", { path, text: r.text, quote });
  showReview(path);
}

async function replyTo(path, comment) {
  const r = await dialog("Reply", [{ type: "text-only", label: comment.text }, { name: "text", label: "Reply" }], "Reply");
  if (!r || !r.text) return;
  await api("POST", "/api/review/reply", { path, comment: comment.id, text: r.text });
  showReview(path);
}

document.querySelector('.side-tabs button[data-side="review"]').addEventListener("click", () => showReview(state.active).catch(fail));
