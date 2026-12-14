/* techwright web: who is signed in, their notifications and account, and roles in spaces.
 * It uses app.js's helpers ($, el, api, dialog, panel, toast, fail, hideMenus, loadProjects).
 */
"use strict";

var me = null;  // var: app.js reads it as window.me

async function loadMe() {
  me = await api("GET", "/api/me");
  $("#user-button").textContent = me.single_user ? "👤 " + me.name : "👤 " + me.login;
  $("#user-button").title = me.single_user ? `Single-user mode: you are ${me.name} <${me.email}>, from git config` : `${me.name} <${me.email}>`;
  $("#notes-badge").hidden = me.single_user;
  showUnread(me.unread);
}

function showUnread(count) {
  const badge = $("#notes-unread");
  badge.textContent = count;
  badge.hidden = !count;
}

// --- notifications -----------------------------------------------------------------------------

async function showNotes() {
  const menu = $("#notes-menu");
  if (!menu.hidden) { menu.hidden = true; return; }
  hideMenus();
  const notes = await api("GET", "/api/notifications");
  const when = (t) => new Date(t * 1000).toLocaleString(undefined, { dateStyle: "short", timeStyle: "short" });
  menu.replaceChildren(
    el("div", { class: "label" }, "Notifications"),
    ...(notes.length ? notes.map((note) => el("div", { class: "note" + (note.read ? "" : " unread") },
      el("div", {}, note.text), el("div", { class: "muted" }, when(note.created)))) : [el("p", { class: "muted" }, "Nothing yet.")]),
  );
  menu.hidden = false;
  if (notes.some((n) => !n.read)) showUnread((await api("POST", "/api/notifications/read", {})).unread);
}

// --- the user's menu -------------------------------------------------------------------------------

function userMenu() {
  const menu = $("#user-menu");
  if (!menu.hidden) { menu.hidden = true; return; }
  hideMenus();
  const item = (text, run, danger = false) => el("button", { class: danger ? "danger" : "", onclick: () => { hideMenus(); Promise.resolve(run()).catch(fail); } }, text);
  const items = [el("div", { class: "label" }, `${me.name} <${me.email}>`)];
  if (me.single_user) {
    items.push(el("p", { class: "muted menu-note" }, "Single-user mode: no accounts, so whoever reaches this page is you."),
      item("Today's page", () => openToday()), item("Capture to my inbox…", () => captureNote()), el("hr"),
      item("Add an account, to share this server…", firstAccount));
  } else {
    items.push(item("Today's page", () => openToday()), item("Capture to my inbox…", () => captureNote()), el("hr"),
      item("Account…", account));
    if (!me.github) items.push(item("Change password…", changePassword));
    if (me.admin) items.push(item("Users…", users));
    items.push(el("hr"), item("Sign out", signOut));
  }
  if (me.admin || me.single_user) items.push(el("hr"), item("Quit: stop the server…", quitServer, true));
  menu.replaceChildren(...items);
  menu.hidden = false;
}

async function firstAccount() {
  const r = await dialog("Your account", [
    { type: "text-only", label: "The first account is an admin. Once it is made, everyone signs in, and this page asks you to sign in as it." },
    { name: "login", label: "User name", value: "" },
    { name: "name", label: "Full name, which authors your commits", value: me.name },
    { name: "email", label: "Email", value: me.email },
    { name: "password", type: "password", label: "Password (8 characters or more)" },
  ], "Make the account");
  if (!r) return;
  await api("POST", "/api/users", r);
  location.reload();
}

async function account() {
  const fields = [];
  if (!me.github) fields.push({ name: "name", label: "Full name", value: me.name }, { name: "email", label: "Email", value: me.email });
  else fields.push({ type: "text-only", label: `Your name and email come from GitHub: ${me.name} <${me.email}>.` });
  fields.push({ name: "ntfy_topic", label: "ntfy topic, to get notifications on your phone (empty: none)", value: me.ntfy_topic, placeholder: "a topic only you know" });
  const r = await dialog("Account", fields, "Save");
  if (!r) return;
  await api("PUT", "/api/me", r);
  await loadMe();
  toast("Saved");
}

async function changePassword() {
  const r = await dialog("Change password", [
    { name: "current", type: "password", label: "Current password" },
    { name: "new", type: "password", label: "New password (8 characters or more)" },
  ], "Change");
  if (!r) return;
  await api("POST", "/api/me/password", r);
  toast("Password changed");
}

async function quitServer() {
  const others = me.single_user ? "" : " Everyone using it is disconnected.";
  if (!confirm(`Stop techwright web?${others} Live edits are saved first. Start it again with techwright web.`)) return;
  await api("DELETE", "/api/server");
  document.body.replaceChildren(el("main", { class: "stopped" }, el("h1", {}, "techwright web has stopped"),
    el("p", {}, "Your edits are saved. Start it again with ", el("code", {}, "techwright web"), ", then reload this page.")));
}

async function signOut() {
  await api("POST", "/auth/logout");
  location.href = "/login";
}

// --- accounts (admins) ----------------------------------------------------------------------------

function users() {
  return panel("Users", async (body, refill) => {
    const list = await api("GET", "/api/users");
    const row = (u) => el("tr", {},
      el("td", {}, el("b", {}, u.login), u.admin ? el("span", { class: "tag" }, "admin") : null),
      el("td", {}, u.name, el("div", { class: "muted" }, u.email)),
      el("td", { class: "muted" }, u.github ? "GitHub" : u.awaiting_github ? "GitHub, not signed in yet" : "password"),
      el("td", { class: "actions" },
        u.login === me.login ? null : el("button", { type: "button", class: "small", onclick: () => api("PATCH", "/api/users/" + encodeURIComponent(u.login), { admin: !u.admin }).then(refill, fail) }, u.admin ? "Not admin" : "Make admin"),
        u.github || u.awaiting_github ? null : el("button", { type: "button", class: "small", onclick: () => resetPassword(u.login).catch(fail) }, "Password…"),
        u.login === me.login ? null : el("button", { type: "button", class: "small danger", onclick: () => removeUser(u.login).catch(fail) }, "Remove")));
    body.replaceChildren(
      el("table", { class: "people" }, ...list.map(row)),
      el("div", { class: "modal-row" },
        el("button", { type: "button", onclick: () => addUser(false).catch(fail) }, "Add a local account…"),
        el("button", { type: "button", onclick: () => addUser(true).catch(fail) }, "Add a GitHub user…")),
    );
  });
}

async function addUser(github) {
  const fields = [{ name: "login", label: github ? "Their GitHub user name" : "User name" }];
  if (!github) fields.push({ name: "name", label: "Full name" }, { name: "email", label: "Email" },
    { name: "password", type: "password", label: "Password (8 characters or more); they can change it" });
  fields.push({ name: "admin", type: "check", label: "An admin of the server and every space" });
  const r = await dialog(github ? "Add a GitHub user" : "Add a local account", fields, "Add");
  if (!r) return users();
  await api("POST", "/api/users", github ? { login: r.login, admin: r.admin } : r);
  toast(github ? `${r.login} can now sign in with GitHub` : `Added ${r.login}`);
  return users();
}

async function resetPassword(login) {
  const r = await dialog(`Password of ${login}`, [{ name: "password", type: "password", label: "New password (8 characters or more)" }], "Set");
  if (r) { await api("PATCH", "/api/users/" + encodeURIComponent(login), { password: r.password }); toast("Password set"); }
  return users();
}

async function removeUser(login) {
  const ok = await confirmBox("Remove account", `Remove ${login}? Their roles and notifications go too.`, "Remove");
  if (ok) await api("DELETE", "/api/users/" + encodeURIComponent(login));
  return users();
}

// --- roles in a project's spaces -------------------------------------------------------------------

function spaceRoles(project) {
  return panel(`Roles in ${project}`, async (body, refill) => {
    const info = await api("GET", "/api/spaces" + q({ project }));
    const parts = [];
    if (me.single_user) parts.push(el("p", { class: "muted" }, "Single-user mode: you can do everything. Roles apply once the server has accounts."));
    parts.push(el("p", { class: "muted" }, `Someone signed in has the ${info.default_role} role in a shared space that gives them none.` +
      " Roles come from techwright.yml (spaces:) and from here; the higher one counts."));
    for (const space of info.spaces) {
      const title = space.id === project ? `${project} (the whole project)` : `${space.id} (${space.folder})`;
      const block = el("div", { class: "space" }, el("h3", {}, title, el("span", { class: "tag" }, "you: " + space.role)));
      if (space.granted) {
        const fromFile = Object.entries(space.from_file || {}).flatMap(([role, logins]) => logins.map((login) => `${login}: ${role}`));
        if (fromFile.length) block.append(el("div", { class: "muted" }, "From techwright.yml: " + fromFile.join(", ")));
        const rows = Object.entries(space.granted).map(([login, role]) => el("tr", {}, el("td", {}, login), el("td", {}, role),
          el("td", { class: "actions" }, el("button", { type: "button", class: "small danger", onclick: () => grant(space.id, login, null).then(refill, fail) }, "Take away"))));
        if (rows.length) block.append(el("table", { class: "people" }, ...rows));
        block.append(el("button", { type: "button", class: "small", onclick: () => giveRole(space.id, info.roles).catch(fail) }, "Give a role…"));
      }
      parts.push(block);
    }
    body.replaceChildren(...parts);
  });
}

async function giveRole(space, roles) {
  const people = await api("GET", "/api/users");
  const r = await dialog(`Give a role in ${space}`, [
    { name: "login", type: "select", label: "Who", options: people.map((u) => [u.login, `${u.login} (${u.name})`]) },
    { name: "role", type: "select", label: "Role", value: "author", options: roles.map((role) => [role, role]) },
  ], "Give");
  if (r) await grant(space, r.login, r.role);
  return spaceRoles(space.split(":")[0]);
}

const grant = (space, login, role) => api("PUT", `/api/spaces/${encodeURIComponent(space)}/roles`, { login, role });

// --- start -----------------------------------------------------------------------------------------

$("#user-button").addEventListener("click", () => userMenu());
$("#notes-badge").addEventListener("click", () => showNotes().catch(fail));
var meReady = loadMe().catch(fail);  // app.js waits for it before opening a file live
setInterval(() => { if (me && !me.single_user && !document.hidden) api("GET", "/api/me").then((m) => showUnread(m.unread)).catch(() => {}); }, 30000);
