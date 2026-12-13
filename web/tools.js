/* Template tools: capture a template from the target window, and test one. */
(function () {
  "use strict";
  const bm = window.bm;
  const $ = (id) => document.getElementById(id);

  function esc(s) {
    return String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  }

  function openModal(html) {
    $("modal-box").innerHTML = html;
    $("modal").classList.remove("hidden");
  }
  function closeModal() {
    $("modal").classList.add("hidden");
    $("modal-box").innerHTML = "";
  }
  bm.esc = esc;
  bm.openModal = openModal;
  bm.closeModal = closeModal;
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && !$("modal").classList.contains("hidden")) closeModal();
  });

  function needTarget() {
    if (!bm.settings.target_window) {
      bm.log("Pick a target window first", "error");
      return false;
    }
    return true;
  }

  // ---- capture -------------------------------------------------------------------
  // presetName: re-capture an existing template under the same name (no "replace?" question for it).
  async function captureTemplate(presetName) {
    if (typeof presetName !== "string") presetName = "";
    if (!needTarget()) return;
    // Capture right away: Background mode captures covered windows, Foreground brings the window to front.
    const r = await bm.api("POST", "/api/capture", { settings: bm.settings });
    if (!r.ok) {
      openModal('<h2>Capture template</h2><p class="err">' + esc((r.data && r.data.error) || "Capture failed") +
        '</p><div class="modal-row"><button id="m-close">Close</button></div>');
      $("m-close").onclick = closeModal;
      return;
    }
    showCropper(r.data.width, r.data.height, presetName);
  }
  bm.recapture = captureTemplate;

  function showCropper(width, height, presetName) {
    openModal(
      '<h2>' + (presetName ? "Re-capture '" + esc(presetName) + "': drag a new box" : "Drag a box around the thing to find") + '</h2>' +
      '<div class="shot-wrap" id="shot-wrap"><img id="capture-img" draggable="false" width="' + width +
      '" height="' + height + '" src="/api/capture.png?t=' + Date.now() + '"><div class="sel-box" id="sel-box" hidden></div></div>' +
      '<div class="modal-row"><span id="sel-info">No box yet</span></div>' +
      '<div class="modal-row"><label>Name <input type="text" id="tpl-name" placeholder="확인 버튼" maxlength="64"></label>' +
      '<button id="tpl-save" class="primary">Save template</button><button id="tpl-cancel">Cancel</button>' +
      '<span class="err" id="tpl-error"></span></div>'
    );
    const img = $("capture-img");
    const boxEl = $("sel-box");
    let start = null;
    let box = null;

    function point(e) {
      const r = img.getBoundingClientRect();
      return {
        x: Math.round(Math.min(width, Math.max(0, e.clientX - r.left))),
        y: Math.round(Math.min(height, Math.max(0, e.clientY - r.top))),
      };
    }
    function draw(a, b) {
      box = { x: Math.min(a.x, b.x), y: Math.min(a.y, b.y), w: Math.abs(a.x - b.x), h: Math.abs(a.y - b.y) };
      Object.assign(boxEl.style, { left: box.x + "px", top: box.y + "px", width: box.w + "px", height: box.h + "px" });
      boxEl.hidden = false;
      $("sel-info").textContent = "Box at x " + box.x + ", y " + box.y + " - " + box.w + " x " + box.h + " pixels";
    }
    $("shot-wrap").addEventListener("mousedown", (e) => {
      if (e.button !== 0) return;
      e.preventDefault();
      start = point(e);
      draw(start, start);
    });
    window.addEventListener("mousemove", function move(e) {
      if (!document.body.contains(img)) return window.removeEventListener("mousemove", move);
      if (start) draw(start, point(e));
    });
    window.addEventListener("mouseup", function up(e) {
      if (!document.body.contains(img)) return window.removeEventListener("mouseup", up);
      if (start) draw(start, point(e));
      start = null;
    });

    $("tpl-cancel").onclick = closeModal;
    $("tpl-save").onclick = async () => {
      const name = $("tpl-name").value.trim();
      const err = $("tpl-error");
      err.textContent = "";
      if (!box || box.w < 4 || box.h < 4) return (err.textContent = "Drag a box first (at least 4 x 4 pixels).");
      if (!bm.NAME_RE.test(name)) return (err.textContent = "Use 1-64 letters (Korean is fine), numbers, spaces, - or _. No space at the start or end.");
      if (name !== presetName && bm.templateNames.includes(name) && !window.confirm("Replace the template '" + name + "'?")) return;
      const r = await bm.api("POST", "/api/templates", Object.assign({ name }, box));
      if (!r.ok) return (err.textContent = (r.data && r.data.error) || "Save failed");
      await bm.refreshTemplates();
      bm.log((name === presetName ? "Re-captured" : "Saved") + " template '" + name + "' (" + box.w + " x " + box.h + ")");
      closeModal();
    };
    $("tpl-name").value = presetName;
    $("tpl-name").focus();
  }

  // ---- test ------------------------------------------------------------------------
  function testTemplate() {
    if (!bm.templateNames.length) {
      bm.log("No templates yet: capture one first", "warning");
      return;
    }
    const options = bm.templateNames.map((n) => '<option value="' + esc(n) + '">' + esc(n) + "</option>").join("");
    openModal(
      '<h2>Test template</h2>' +
      '<div class="modal-row"><label>Template <select id="test-name">' + options + '</select></label>' +
      '<label>Confidence <input type="range" id="test-conf" min="0.5" max="0.99" step="0.01" value="0.85"> ' +
      '<span id="test-conf-val">0.85</span></label>' +
      '<label><input type="checkbox" id="test-color"> match colors</label>' +
      '<button id="test-run" class="primary">Test now</button><button id="test-close">Close</button></div>' +
      '<div class="modal-row"><b id="test-result"></b></div>' +
      '<div class="shot-wrap" id="test-wrap" hidden><img id="test-img" draggable="false"></div>'
    );
    $("test-conf").oninput = (e) => ($("test-conf-val").textContent = Number(e.target.value).toFixed(2));
    $("test-close").onclick = closeModal;
    $("test-run").onclick = async () => {
      if (!needTarget()) return;
      const name = $("test-name").value;
      const confidence = Number($("test-conf").value);
      const result = $("test-result");
      result.textContent = "Searching...";
      const r = await bm.api("POST", "/api/templates/" + encodeURIComponent(name) + "/test",
        { settings: bm.settings, confidence, use_color: $("test-color").checked });
      if (!r.ok) {
        result.textContent = (r.data && r.data.error) || "Test failed";
        result.className = "err";
        return;
      }
      const d = r.data;
      result.className = "";
      result.textContent = d.width === 0
        ? "score 0 (the template is bigger than the window)"
        : "score " + d.score.toFixed(2) + (d.found ? " (found)" : " (below confidence " + confidence.toFixed(2) + ")");
      const wrap = $("test-wrap");
      wrap.querySelectorAll(".match-box").forEach((m) => m.remove());
      $("test-img").src = "/api/capture.png?t=" + Date.now();
      wrap.hidden = false;
      if (d.width > 0) {
        const m = document.createElement("div");
        m.className = "match-box" + (d.found ? "" : " weak");
        Object.assign(m.style, { left: d.left + "px", top: d.top + "px", width: d.width + "px", height: d.height + "px" });
        wrap.appendChild(m);
      }
    };
  }

  // ---- buttons ----------------------------------------------------------------------
  function addButtons() {
    const slot = $("tools-slot");
    slot.innerHTML =
      '<button id="capture-btn" title="Capture a template image from the target window">Capture</button>' +
      '<button id="test-btn" title="Check whether a template is found in the target window now">Test</button>' +
      '<button id="manage-btn" title="Rename, re-capture or delete templates and saved macros">Manage</button>';
    $("manage-btn").onclick = () => bm.openManage();
    $("capture-btn").onclick = () => captureTemplate();
    $("test-btn").onclick = testTemplate;
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", addButtons);
  else addButtons();
})();
