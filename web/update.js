/* Updater: shows the version, checks GitHub for a newer one, installs it in one click. */
(function () {
  "use strict";
  const $ = (id) => document.getElementById(id);
  let latest = null; // version offered by GitHub, when newer

  function setButton(text, title, available) {
    const btn = $("update-btn");
    $("update-text").textContent = text;
    btn.title = title;
    btn.classList.toggle("available", !!available);
  }

  async function showVersion() {
    const r = await bm.api("GET", "/api/version");
    if (r.ok) $("version-label").textContent = "v" + r.data.version;
    return r.ok ? r.data.version : null;
  }

  async function check(quiet) {
    const btn = $("update-btn");
    btn.disabled = true;
    setButton("…", "Checking GitHub for a newer version");
    try {
      const r = await bm.api("GET", "/api/update/check");
      if (!r.ok) {
        latest = null;
        setButton("\u21bb", "Check for updates. Last check failed: " + (r.data ? r.data.error : r.status));
        if (!quiet) bm.log("Update check failed: " + (r.data ? r.data.error : r.status), "warning");
      } else if (r.data.available) {
        latest = r.data.latest;
        setButton("\u2192 update to v" + latest, "Install version " + latest + " from GitHub", true);
        bm.log("A new version is available: v" + latest + " (you have v" + r.data.current + ").", "info");
      } else {
        latest = null;
        setButton("\u21bb", "Check for updates. You have the latest version (v" + r.data.current + ")");
        if (!quiet) bm.log("You have the latest version (v" + r.data.current + ").", "info");
      }
    } finally {
      btn.disabled = false;
    }
  }

  async function waitForNewVersion(version) {
    const deadline = Date.now() + 120000;
    await new Promise((ok) => setTimeout(ok, 2000));
    while (Date.now() < deadline) {
      try {
        const r = await bm.api("GET", "/api/version");
        if (r.ok && r.data.version === version) return true;
      } catch (e) { /* server is restarting */ }
      await new Promise((ok) => setTimeout(ok, 1000));
    }
    return false;
  }

  async function install() {
    const msg = "Update BlockMacro to v" + latest + "?\n\n" +
      "Your macros and templates are kept. A copy of the current version goes to the 'backup' folder. " +
      "BlockMacro restarts and this page reloads by itself.";
    if (!window.confirm(msg)) return;
    const btn = $("update-btn");
    btn.disabled = true;
    setButton("downloading…", "Downloading the new version", true);
    bm.log("Downloading v" + latest + " from GitHub…", "info");
    const r = await bm.api("POST", "/api/update/apply");
    if (!r.ok) {
      btn.disabled = false;
      setButton("\u2192 update to v" + latest, "Install version " + latest + " from GitHub", true);
      bm.log("Update failed: " + (r.data ? r.data.error : r.status), "error");
      return;
    }
    setButton("restarting…", "BlockMacro is restarting", true);
    bm.log("Installed v" + r.data.version + ". Restarting BlockMacro…", "info");
    if (await waitForNewVersion(r.data.version)) {
      location.reload();
    } else {
      btn.disabled = false;
      setButton("\u21bb", "Check for updates");
      bm.log("BlockMacro did not come back. Close its window and start it again with start.bat.", "error");
    }
  }

  async function init() {
    await showVersion();
    $("update-btn").addEventListener("click", () => (latest ? install() : check(false)));
    check(true);
  }

  if (window.bm && bm.ready) init();
  else document.addEventListener("bm-ready", init);
})();
