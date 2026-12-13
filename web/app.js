/* BlockMacro editor: workspace, settings, run controls, live status, save/load. */
(function () {
  "use strict";
  const bm = (window.bm = window.bm || {});
  const $ = (id) => document.getElementById(id);
  const AUTOSAVE = "_autosave";
  // Same rule as blockmacro/storage.py check_name: letters/numbers in any language, space, - and _.
  const NAME_RE = /^(?! )(?!.* $)(?!(con|prn|aux|nul|com[0-9]|lpt[0-9])$)[\p{L}\p{N} _-]{1,64}$/iu;

  bm.settings = { input_mode: "background", target_window: "" };
  bm.NAME_RE = NAME_RE;
  let lastSeq = 0;
  let lastState = "";
  let errorMark = null; // {id, colour}
  let loading = false;

  // ---- helpers -------------------------------------------------------------
  async function api(method, path, body) {
    const opts = { method, headers: {} };
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(path, opts);
    let data = null;
    try { data = await res.json(); } catch (e) { data = null; }
    return { ok: res.ok, status: res.status, data };
  }
  bm.api = api;

  bm.log = function (text, level) {
    const div = document.createElement("div");
    div.className = "line " + (level || "info");
    div.textContent = text;
    const log = $("log");
    log.appendChild(div);
    while (log.childNodes.length > 300) log.removeChild(log.firstChild);
    log.scrollTop = log.scrollHeight;
  };

  function emptyWorkspaceJson() {
    return { blocks: { languageVersion: 0, blocks: [{ type: "macro_start", x: 40, y: 40 }] } };
  }

  bm.currentMacro = function () {
    return {
      version: 1,
      settings: { input_mode: bm.settings.input_mode, target_window: bm.settings.target_window },
      workspace: Blockly.serialization.workspaces.save(bm.workspace),
    };
  };

  // ---- templates -------------------------------------------------------------
  bm.refreshTemplates = async function () {
    const r = await api("GET", "/api/templates");
    bm.templateNames = r.ok ? r.data.names : [];
    if (!bm.workspace) return;
    for (const block of bm.workspace.getAllBlocks(false)) {
      const f = block.getField("TEMPLATE");
      if (f) {
        const v = f.getValue();
        f.setValue(v);
        f.forceRerender();
      }
    }
  };

  // ---- windows ---------------------------------------------------------------
  async function refreshWindows() {
    const sel = $("window-select");
    const r = await api("GET", "/api/windows");
    const titles = r.ok ? r.data.titles : [];
    sel.innerHTML = "";
    const add = (value, label) => {
      const o = document.createElement("option");
      o.value = value;
      o.textContent = label;
      sel.appendChild(o);
    };
    add("", "(pick a window)");
    const current = bm.settings.target_window;
    if (current && !titles.includes(current)) add(current, current + " (not open)");
    for (const t of titles) add(t, t);
    sel.value = current;
    if (!r.ok) bm.log((r.data && r.data.error) || "Could not list windows", "error");
  }

  // ---- macros: load/save -------------------------------------------------------
  function applyMacro(macro) {
    loading = true;
    try {
      bm.settings = Object.assign({ input_mode: "background", target_window: "" }, macro.settings || {});
      $("mode-select").value = bm.settings.input_mode;
      bm.workspace.clear();
      Blockly.serialization.workspaces.load(macro.workspace || emptyWorkspaceJson(), bm.workspace);
      if (!bm.workspace.getTopBlocks(false).length) {
        Blockly.serialization.workspaces.load(emptyWorkspaceJson(), bm.workspace);
      }
    } finally {
      loading = false;
    }
    refreshWindows();
  }

  let saveTimer = null;
  function scheduleAutosave() {
    if (loading) return;
    clearTimeout(saveTimer);
    saveTimer = setTimeout(autosaveNow, 500);
  }
  async function autosaveNow() {
    clearTimeout(saveTimer);
    const r = await api("PUT", "/api/macros/" + AUTOSAVE, bm.currentMacro());
    if (!r.ok) bm.log("Autosave failed: " + ((r.data && r.data.error) || r.status), "error");
  }
  bm.autosaveNow = autosaveNow;

  // After a template rename: blocks in the open workspace follow, then autosave.
  // Not an undo step: Ctrl+Z must not bring back a name whose file is gone.
  bm.renameTemplateRefs = function (oldName, newName) {
    Blockly.Events.disable();
    try {
      for (const block of bm.workspace.getAllBlocks(false)) {
        const f = block.getField("TEMPLATE");
        if (f && f.getValue() === oldName) f.setValue(newName);
      }
    } finally {
      Blockly.Events.enable();
    }
    return autosaveNow();
  };

  bm.refreshMacroList = refreshMacroList;
  async function refreshMacroList() {
    const sel = $("load-select");
    const r = await api("GET", "/api/macros");
    sel.innerHTML = '<option value="">Load&hellip;</option>';
    for (const n of (r.ok ? r.data.names : [])) {
      const o = document.createElement("option");
      o.value = n;
      o.textContent = n;
      sel.appendChild(o);
    }
  }

  async function saveAs() {
    const name = (window.prompt("Save macro as (letters - Korean is fine - numbers, spaces, - and _):", "") || "").trim();
    if (!name) return;
    if (!NAME_RE.test(name) || name.startsWith("_")) {
      bm.log("Invalid name '" + name + "'", "error");
      return;
    }
    // Case-insensitive: on Windows "Farm" and "farm" are the same file.
    const same = [...$("load-select").options].map((o) => o.value).find((v) => v && v.toLowerCase() === name.toLowerCase());
    if (same && !window.confirm("Replace the saved macro '" + same + "'?")) return;
    const r = await api("PUT", "/api/macros/" + encodeURIComponent(name), bm.currentMacro());
    if (r.ok) {
      bm.log("Saved '" + name + "'");
      refreshMacroList();
    } else {
      bm.log((r.data && r.data.error) || "Save failed", "error");
    }
  }

  bm.loadNamed = loadNamed;
  async function loadNamed(name) {
    if (!name) return;
    const r = await api("GET", "/api/macros/" + encodeURIComponent(name));
    if (!r.ok) {
      bm.log((r.data && r.data.error) || "Could not load '" + name + "'", "error");
      return;
    }
    applyMacro(r.data);
    await autosaveNow();
    bm.log("Loaded '" + name + "'");
  }

  // ---- run controls --------------------------------------------------------------
  function clearErrorMark() {
    if (!errorMark) return;
    const b = bm.workspace.getBlockById(errorMark.id);
    if (b) {
      b.setColour(errorMark.colour);
      b.setWarningText(null);
    }
    errorMark = null;
  }

  async function run() {
    clearErrorMark();
    await autosaveNow();
    const r = await api("POST", "/api/run", bm.currentMacro());
    if (!r.ok) bm.log((r.data && r.data.error) || "Could not start", "error");
  }

  async function togglePause() {
    await api("POST", lastState === "paused" ? "/api/resume" : "/api/pause");
  }

  // ---- status polling -------------------------------------------------------------
  function markError(blockId, message) {
    const b = blockId && bm.workspace.getBlockById(blockId);
    if (!b) return;
    clearErrorMark();
    errorMark = { id: blockId, colour: b.getColour() };
    b.setColour("#d32f2f");
    b.setWarningText(message);
    b.select();
    bm.workspace.centerOnBlock(blockId);
  }

  async function poll() {
    try {
      const r = await api("GET", "/api/status?since=" + lastSeq);
      if (r.ok) {
        const st = r.data;
        for (const e of st.log) bm.log(e.text, e.level);
        lastSeq = st.last_seq;
        const badge = $("state-badge");
        badge.textContent = st.state;
        badge.className = "badge " + st.state;
        $("pause-btn").innerHTML = st.state === "paused" ? "&#9654; Resume" : "&#10073;&#10073; Pause";
        if (st.state === "running" || st.state === "paused") {
          bm.workspace.highlightBlock(st.block_id || null);
        } else if (lastState === "running" || lastState === "paused") {
          bm.workspace.highlightBlock(null);
        }
        if (st.state === "error" && lastState !== "error") markError(st.error_block_id, st.error);
        lastState = st.state;
      }
    } catch (e) {
      /* server restarting; keep polling */
    }
    setTimeout(poll, 150);
  }

  // ---- startup ----------------------------------------------------------------------
  async function init() {
    bm.workspace = Blockly.inject("blockly", {
      toolbox: bm.toolbox,
      media: "vendor/blockly/media/",
      trashcan: true,
      zoom: { controls: true, wheel: true, startScale: 0.95 },
      grid: { spacing: 24, length: 3, colour: "#e4e7eb", snap: true },
      move: { scrollbars: true, drag: true, wheel: false },
    });
    bm.workspace.addChangeListener(Blockly.Events.disableOrphans);
    bm.workspace.addChangeListener((e) => {
      if (!e.isUiEvent) scheduleAutosave();
    });

    // Templates first: dropdown values are checked against the list when a workspace loads.
    await bm.refreshTemplates();
    const r = await api("GET", "/api/macros/" + AUTOSAVE);
    if (r.ok) {
      applyMacro(r.data);
    } else {
      if (r.status === 422) bm.log("The autosaved macro was damaged, starting with an empty one: " + r.data.error, "warning");
      applyMacro({ settings: bm.settings, workspace: emptyWorkspaceJson() });
    }
    refreshMacroList();

    $("window-select").addEventListener("change", (e) => {
      bm.settings.target_window = e.target.value;
      autosaveNow();
    });
    $("window-refresh").addEventListener("click", refreshWindows);
    $("mode-select").addEventListener("change", (e) => {
      bm.settings.input_mode = e.target.value;
      autosaveNow();
    });
    $("run-btn").addEventListener("click", run);
    $("pause-btn").addEventListener("click", togglePause);
    $("stop-btn").addEventListener("click", () => api("POST", "/api/stop"));
    $("save-btn").addEventListener("click", saveAs);
    $("load-select").addEventListener("change", (e) => {
      const name = e.target.value;
      e.target.value = "";
      loadNamed(name);
    });
    $("log-clear").addEventListener("click", () => ($("log").innerHTML = ""));

    // Skip log lines from before the page opened.
    const st = await api("GET", "/api/status");
    if (st.ok) lastSeq = st.data.last_seq;
    poll();
    bm.ready = true;
    document.dispatchEvent(new Event("bm-ready"));
  }

  window.addEventListener("load", init);
})();
