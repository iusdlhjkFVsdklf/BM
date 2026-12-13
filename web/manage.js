/* Manage window: rename, re-capture and delete templates; open, rename, duplicate and delete macros. */
(function () {
  "use strict";
  const bm = window.bm;
  const $ = (id) => document.getElementById(id);
  const enc = encodeURIComponent;
  let tab = "templates";

  function errorText(r) {
    return (r.data && r.data.error) || "Failed (" + r.status + ")";
  }

  // unchanged: the item's own name (rename) — answering with it does nothing.
  function askName(question, suggestion, unchanged) {
    const name = (window.prompt(question + " (letters - Korean is fine - numbers, spaces, - and _):", suggestion) || "").trim();
    if (!name || name === unchanged) return null;
    if (!bm.NAME_RE.test(name)) {
      window.alert("Invalid name '" + name + "'. Use 1-64 letters, numbers, spaces, - or _. No space at the start or end.");
      return null;
    }
    return name;
  }

  function plural(n, word) {
    return n + " " + word + (n === 1 ? "" : "s");
  }

  // ---- templates ---------------------------------------------------------------
  async function renameTemplate(t) {
    const name = askName("New name for the template '" + t.name + "'", t.name, t.name);
    if (!name) return;
    await bm.autosaveNow(); // nothing pending that could still write the old name
    const r = await bm.api("POST", "/api/templates/" + enc(t.name) + "/rename", { new_name: name });
    if (!r.ok) return window.alert(errorText(r));
    await bm.refreshTemplates();
    await bm.renameTemplateRefs(t.name, name);
    bm.log("Renamed template '" + t.name + "' to '" + name + "' (" + plural(r.data.updated.length, "saved macro") + " updated)");
    if (r.data.failed.length) {
      const msg = "Renamed, but these saved macros could not be updated (file in use?): " + r.data.failed.join(", ") +
        ". They still use '" + t.name + "': open each one and pick '" + name + "' in its image blocks.";
      bm.log(msg, "warning");
      window.alert(msg);
    }
    render();
  }

  async function deleteTemplate(t) {
    let msg = "Delete the template '" + t.name + "'?";
    if (t.used_by.length) msg += "\n\nThese saved macros still use it: " + t.used_by.join(", ");
    msg += "\n\nIt is moved to the 'trash' folder.";
    if (!window.confirm(msg)) return;
    const r = await bm.api("DELETE", "/api/templates/" + enc(t.name));
    if (!r.ok) return window.alert(errorText(r));
    await bm.refreshTemplates();
    bm.log("Deleted template '" + t.name + "' (moved to trash)");
    render();
  }

  function templatesHtml(list) {
    if (!list.length) return '<p class="empty">No templates yet. Use Capture to make one.</p>';
    return '<div class="tpl-grid">' + list.map((t, i) =>
      '<div class="tpl-card">' +
        '<div class="tpl-pic"><img src="/api/templates/' + enc(t.name) + '.png?t=' + Date.now() + '" alt=""></div>' +
        '<div class="tpl-name">' + bm.esc(t.name) + '</div>' +
        '<div class="tpl-meta">' + t.width + ' × ' + t.height + ' · used by ' + plural(t.used_by.length, "macro") + '</div>' +
        '<div class="tpl-actions">' +
          '<button data-act="rename" data-i="' + i + '">Rename</button>' +
          '<button data-act="recapture" data-i="' + i + '">Re-capture</button>' +
          '<button data-act="delete" data-i="' + i + '" class="danger-outline">Delete</button>' +
        '</div></div>').join("") + '</div>';
  }

  // ---- macros -------------------------------------------------------------------
  async function renameMacro(name) {
    const newName = askName("New name for the macro '" + name + "'", name, name);
    if (!newName) return;
    if (newName.startsWith("_")) return window.alert("Macro names can't start with '_'.");
    const r = await bm.api("POST", "/api/macros/" + enc(name) + "/rename", { new_name: newName });
    if (!r.ok) return window.alert(errorText(r));
    bm.log("Renamed macro '" + name + "' to '" + newName + "'");
    await bm.refreshMacroList();
    render();
  }

  async function duplicateMacro(name) {
    const newName = askName("Name for the copy of '" + name + "'", name + " copy", name);
    if (!newName) return;
    if (newName.startsWith("_")) return window.alert("Macro names can't start with '_'.");
    const r = await bm.api("POST", "/api/macros/" + enc(name) + "/duplicate", { new_name: newName });
    if (!r.ok) return window.alert(errorText(r));
    bm.log("Copied macro '" + name + "' to '" + newName + "'");
    await bm.refreshMacroList();
    render();
  }

  async function deleteMacro(name) {
    if (!window.confirm("Delete the saved macro '" + name + "'?\n\nIt is moved to the 'trash' folder.")) return;
    const r = await bm.api("DELETE", "/api/macros/" + enc(name));
    if (!r.ok) return window.alert(errorText(r));
    bm.log("Deleted macro '" + name + "' (moved to trash)");
    await bm.refreshMacroList();
    render();
  }

  function macrosHtml(list) {
    if (!list.length) return '<p class="empty">No saved macros yet. Use Save as to save one.</p>';
    return '<div class="macro-list">' + list.map((m, i) =>
      '<div class="macro-row"><span class="macro-name">' + bm.esc(m) + '</span>' +
        '<button data-act="open" data-i="' + i + '" class="primary">Open</button>' +
        '<button data-act="rename" data-i="' + i + '">Rename</button>' +
        '<button data-act="duplicate" data-i="' + i + '">Duplicate</button>' +
        '<button data-act="delete" data-i="' + i + '" class="danger-outline">Delete</button></div>').join("") + '</div>';
  }

  // ---- window ---------------------------------------------------------------------
  async function render() {
    const r = await bm.api("GET", "/api/library");
    if (!r.ok) {
      bm.openModal('<h2>Manage</h2><p class="err">' + bm.esc(errorText(r)) + '</p><div class="modal-row"><button id="m-close">Close</button></div>');
      $("m-close").onclick = bm.closeModal;
      return;
    }
    const lib = r.data;
    bm.openModal(
      '<div class="manage-head"><h2>Manage</h2>' +
      '<div class="tabs"><button id="manage-tab-templates" class="' + (tab === "templates" ? "active" : "") + '">Templates (' + lib.templates.length + ')</button>' +
      '<button id="manage-tab-macros" class="' + (tab === "macros" ? "active" : "") + '">Saved macros (' + lib.macros.length + ')</button></div>' +
      '<button id="manage-close">Close</button></div>' +
      '<div id="manage-body" class="manage-body">' + (tab === "templates" ? templatesHtml(lib.templates) : macrosHtml(lib.macros)) + '</div>'
    );
    $("manage-close").onclick = bm.closeModal;
    $("manage-tab-templates").onclick = () => { tab = "templates"; render(); };
    $("manage-tab-macros").onclick = () => { tab = "macros"; render(); };
    $("manage-body").onclick = (e) => {
      const btn = e.target.closest("button[data-act]");
      if (!btn) return;
      const i = Number(btn.dataset.i);
      const act = btn.dataset.act;
      if (tab === "templates") {
        const t = lib.templates[i];
        if (act === "rename") renameTemplate(t);
        else if (act === "delete") deleteTemplate(t);
        else if (act === "recapture") { bm.closeModal(); bm.recapture(t.name); }
      } else {
        const m = lib.macros[i];
        if (act === "open") { bm.closeModal(); bm.loadNamed(m); }
        else if (act === "rename") renameMacro(m);
        else if (act === "duplicate") duplicateMacro(m);
        else if (act === "delete") deleteMacro(m);
      }
    };
  }

  bm.openManage = function (which) {
    if (which) tab = which;
    render();
  };
})();
