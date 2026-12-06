/* techwright web: C4 models. Arranging a workspace's views in Structurizr Local, the elements a workspace defines
 * and the pages that mention them ([[c4:Identifier]]), and what changed in the model in a file's history. It uses
 * app.js's helpers ($, el, api, panel, toast, fail, state, openFile ...).
 */
"use strict";

// --- arranging views ---------------------------------------------------------------------------------------

async function arrangeViews(path) {
  const doc = state.docs.get(path);
  if (doc && doc.dirty) await saveDoc(doc);
  // Opened at once, so the browser does not block it as a pop-up, and pointed at Local when it is ready
  const tab = window.open("about:blank", "_blank");
  if (tab) tab.document.write("<p style='font:15px sans-serif;padding:1em'>Starting Structurizr Local… The first time it can take a minute.</p>");
  toast("Starting Structurizr Local for " + baseName(path));
  try {
    const session = await api("POST", "/api/c4/arrange", { path });
    if (tab) { tab.opener = null; tab.location.href = session.url; } else window.open(session.url, "_blank", "noopener");
    toast(session.kept ? "Arrange the views, then save: the layouts go to workspace.json and are committed in your name"
      : "Layouts are not kept for this file: Structurizr Local keeps them only for workspace.dsl", !session.kept);
  } catch (error) {
    if (tab) tab.close();
    fail(error);
  }
}

$("#arrange-file").addEventListener("click", () => state.active && arrangeViews(state.active));

// --- elements and the pages that mention them ------------------------------------------------------------------

async function showElements(path) {
  const box = $("#backlinks");
  const found = await api("GET", "/api/c4/elements" + q({ path }));
  const named = found.elements.filter((e) => e.identifier);
  box.replaceChildren(el("div", { class: "history-head" }, el("b", {}, "Elements of " + baseName(path)),
    el("span", { class: "muted" }, ` ${found.elements.length}, ${named.length} with an identifier`)),
    el("p", { class: "muted" }, "A page links to an element with [[c4:identifier]]."),
    ...(found.elements.length ? found.elements.map((element) => el("div", { class: "c4-element" },
      el("button", { class: "hit", title: "Go to its definition", onclick: () => openFile(element.path, element.line).catch(fail) },
        el("div", {}, el("b", {}, element.name || element.identifier), el("span", { class: "muted" }, ` ${element.kind}`)),
        el("div", { class: "muted" }, (element.identifier ? `[[c4:${element.identifier}]] · ` : "no identifier · ") + `${element.path}:${element.line}`)),
      ...element.mentions.map((m) => el("button", { class: "hit mention", onclick: () => openFile(m.path, m.line).catch(fail) },
        el("div", {}, "↳ " + m.path, el("span", { class: "muted" }, ` line ${m.line}`))))))
      : [el("p", { class: "muted" }, "No elements found in this file.")]));
}

// --- what changed in the model --------------------------------------------------------------------------------

async function showModelChanges(path, entry) {
  await panel(`Model changes: "${entry.message}"`, async (body) => {
    body.replaceChildren(el("p", { class: "muted" }, el("span", { class: "spin" }), " Reading both versions of the model…"));
    try {
      const result = await api("GET", "/api/c4/diff" + q({ path, commit: entry.commit }));
      const groups = { workspace: "Workspace", element: "Elements", relationship: "Relationships", view: "Views" };
      const parts = [el("p", {}, el("b", {}, result.summary), result.base ? "" : el("span", { class: "muted" }, " (the first version)"))];
      for (const [what, title] of Object.entries(groups)) {
        const mine = result.changes.filter((c) => c.what === what);
        if (!mine.length) continue;
        parts.push(el("h4", {}, title), el("ul", { class: "model-changes" }, ...mine.map((c) => el("li", { class: "section " + c.kind },
          el("b", {}, c.kind), " " + c.name, c.details.length ? el("ul", {}, ...c.details.map((d) => el("li", {}, d))) : null))));
      }
      parts.push(el("details", {}, el("summary", {}, "As Markdown, for a review or a PR"), el("pre", { class: "version-text" }, result.markdown)));
      body.replaceChildren(...parts);
    } catch (error) {
      body.replaceChildren(el("p", { class: "error" }, error.message));
    }
  });
}
