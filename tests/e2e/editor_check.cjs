// Browser check of the block editor against the app in fake mode. Run: node tests/e2e/editor_check.cjs
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { ROOT, startServer, pythonBlockTypes, assert } = require("./common.cjs");

// Field and input names each custom block must have (shared with blockmacro/blocks/*.py).
const IMG = ["TEMPLATE", "CONFIDENCE", "COLOR", "RX", "RY", "RW", "RH"];
const EXPECTED = {
  macro_start: ["DO"], macro_forever: ["DO"], macro_wait: ["SECONDS"], macro_wait_random: ["MIN", "MAX"],
  macro_stop: [], macro_log: ["TEXT"],
  mouse_move: ["X", "Y"], mouse_click: ["BUTTON", "COUNT"], mouse_click_at: ["BUTTON", "COUNT", "X", "Y"],
  mouse_button: ["BUTTON", "ACTION"], mouse_drag: ["X1", "Y1", "X2", "Y2"], mouse_scroll: ["CLICKS"],
  mouse_x: [], mouse_y: [],
  key_press: ["KEY"], key_hold: ["KEY", "ACTION"], key_combo: ["COMBO"], key_type: ["TEXT"],
  image_found: IMG, image_appears: [...IMG, "SECONDS"], image_wait: [...IMG, "TIMEOUT", "ON_TIMEOUT"],
  image_click: [...IMG, "BUTTON", "OFFSET_X", "OFFSET_Y", "ON_MISSING"],
  match_x: [], match_y: [],
};

async function main() {
  const backup = path.join(ROOT, "macros", "_autosave.json");
  const saved = fs.existsSync(backup) ? fs.readFileSync(backup) : null;
  if (saved) fs.unlinkSync(backup);
  const server = await startServer(8799);
  const browser = await chromium.launch();
  const errors = [];
  try {
    const page = await browser.newPage({ viewport: { width: 1400, height: 860 }, deviceScaleFactor: 2 });
    page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
    page.on("pageerror", (e) => errors.push(String(e)));
    page.on("response", (r) => { if (r.status() >= 400 && !r.url().endsWith("/favicon.ico") && !r.url().includes("/api/")) errors.push(r.status() + " " + r.url()); });
    page.on("dialog", (d) => d.accept("e2e check"));
    await page.goto(server.url);
    await page.waitForFunction(() => window.bm && window.bm.ready);

    // 1. toolbox categories
    const cats = await page.evaluate(() => bm.workspace.getToolbox().getToolboxItems().map((i) => i.getName && i.getName()));
    for (const c of ["Control", "Logic", "Math", "Text", "Variables", "Mouse", "Keyboard", "Image"]) {
      assert(cats.includes(c), "toolbox has category " + c + " (got " + cats + ")");
    }

    // 2. every Python block type exists in the editor, and field/input names match
    const pyTypes = pythonBlockTypes();
    const names = await page.evaluate((types) => {
      const out = {};
      for (const t of types) {
        if (!Blockly.Blocks[t]) { out[t] = null; continue; }
        const b = bm.workspace.newBlock(t);
        const n = [];
        for (const input of b.inputList) {
          if (input.name && input.type !== Blockly.inputs.inputTypes.DUMMY) n.push(input.name);
          for (const f of input.fieldRow) if (f.name) n.push(f.name);
        }
        out[t] = n;
        b.dispose();
      }
      return out;
    }, [...pyTypes, "macro_start"]);
    for (const t of pyTypes) assert(names[t] !== null, "editor defines block " + t);
    for (const [t, exp] of Object.entries(EXPECTED)) {
      if (t !== "macro_start") assert(pyTypes.includes(t), "python registers " + t);
      assert(JSON.stringify([...names[t]].sort()) === JSON.stringify([...exp].sort()),
        `${t} has fields/inputs ${exp} (got ${names[t]})`);
    }

    // 3. pick the fake window, load a macro, run it
    await page.selectOption("#window-select", "Fake Game");
    await page.evaluate(() => {
      Blockly.serialization.workspaces.load({ blocks: { languageVersion: 0, blocks: [{
        type: "macro_start", x: 40, y: 40, inputs: { DO: { block: {
          type: "controls_repeat_ext", inputs: {
            TIMES: { shadow: { type: "math_number", fields: { NUM: 2 } } },
            DO: { block: { type: "macro_log", inputs: { TEXT: { shadow: { type: "text", fields: { TEXT: "hello" } } } } } },
          } } } } }] } }, bm.workspace);
    });
    await page.click("#run-btn");
    await page.waitForFunction(() => [...document.querySelectorAll("#log .line")].filter((l) => l.textContent === "hello").length === 2);
    await page.waitForFunction(() => document.getElementById("state-badge").textContent === "idle");

    // 4. save as, reload, load
    await page.click("#save-btn");
    await page.waitForFunction(() => [...document.querySelectorAll("#log .line")].some((l) => l.textContent === "Saved 'e2e check'"));
    await page.reload();
    await page.waitForFunction(() => window.bm && window.bm.ready);
    assert(await page.inputValue("#window-select") === "Fake Game", "target window restored from autosave");
    await page.selectOption("#load-select", "e2e check");
    await page.waitForFunction(() => [...document.querySelectorAll("#log .line")].some((l) => l.textContent === "Loaded 'e2e check'"));
    const types = await page.evaluate(() => bm.workspace.getAllBlocks(false).filter((b) => !b.isShadow()).map((b) => b.type).sort());
    assert(JSON.stringify(types) === JSON.stringify(["controls_repeat_ext", "macro_log", "macro_start"]), "loaded blocks " + types);

    // 5. a template name that no longer exists is kept, not silently swapped
    const kept = await page.evaluate(() => {
      const ws = new Blockly.Workspace();
      Blockly.serialization.workspaces.load({ blocks: { languageVersion: 0, blocks: [
        { type: "image_found", fields: { TEMPLATE: "deleted_tpl" } }] } }, ws);
      const v = ws.getAllBlocks(false)[0].getFieldValue("TEMPLATE");
      ws.dispose();
      return v;
    });
    assert(kept === "deleted_tpl", "missing template name kept (got " + kept + ")");
    const label = await page.evaluate(() => {
      const b = bm.workspace.newBlock("image_found");
      b.setFieldValue("deleted_tpl", "TEMPLATE");
      b.initSvg(); b.render();
      const t = b.getField("TEMPLATE").getText();
      b.dispose();
      return t;
    });
    assert(label === "deleted_tpl (missing)", "missing template shown as missing (got " + label + ")");

    // 6. break inside "repeat forever" is allowed (not disabled)
    const breakOk = await page.evaluate(() => {
      bm.workspace.clear();
      Blockly.serialization.workspaces.load({ blocks: { languageVersion: 0, blocks: [{
        type: "macro_start", x: 40, y: 40, inputs: { DO: { block: { type: "macro_forever", inputs: { DO: { block: {
          type: "controls_flow_statements", id: "brk", fields: { FLOW: "BREAK" } } } } } } } }] } }, bm.workspace);
      return bm.workspace.getBlockById("brk").isEnabled();
    });
    assert(breakOk, "break block enabled inside repeat forever");

    // 8. screenshot of a realistic macro for the README
    await page.evaluate(() => {
      bm.workspace.clear();
      Blockly.serialization.workspaces.load({ blocks: { languageVersion: 0, blocks: [{
        type: "macro_start", x: 30, y: 30, inputs: { DO: { block: { type: "macro_forever", inputs: { DO: { block: {
          type: "controls_if", inputs: {
            IF0: { block: { type: "image_found", fields: { TEMPLATE: "ok_button" } } },
            DO0: { block: { type: "image_click", fields: { TEMPLATE: "ok_button" } } } },
          next: { block: { type: "macro_wait", inputs: { SECONDS: { shadow: { type: "math_number", fields: { NUM: 1 } } } } } },
        } } } } } } }] } }, bm.workspace);
      bm.autosaveNow();
    });
    await page.waitForTimeout(300);
    fs.mkdirSync(path.join(ROOT, "docs"), { recursive: true });
    await page.screenshot({ path: path.join(ROOT, "docs", "screenshot-editor.png") });

    // 7. a failing block turns red
    await page.evaluate(() => {
      bm.workspace.clear();
      Blockly.serialization.workspaces.load({ blocks: { languageVersion: 0, blocks: [{
        type: "macro_start", x: 40, y: 40, inputs: { DO: { block: {
          type: "key_press", id: "badkey", fields: { KEY: "banana" } } } } }] } }, bm.workspace);
    });
    await page.click("#run-btn");
    await page.waitForFunction(() => document.getElementById("state-badge").textContent === "error");
    await page.waitForFunction(() => bm.workspace.getBlockById("badkey").getColour().toLowerCase() === "#d32f2f");

    // 9. updater: version shown; in fake mode the check reports "latest version"
    const version = fs.readFileSync(path.join(ROOT, "VERSION"), "utf8").trim();
    await page.waitForFunction((v) => document.getElementById("version-label").textContent === "v" + v, version);
    await page.click("#update-btn");
    await page.waitForFunction(() => document.getElementById("update-btn").title.includes("You have the latest version"));
    const logText = await page.textContent("#log");
    assert(logText.includes("You have the latest version (v" + version + ")"), "update check logged: " + logText.slice(-200));

    const real = errors.filter((e) => !e.startsWith("Failed to load resource"));
    assert(real.length === 0, "no console errors: " + real.join(" | "));
    console.log("OK");
  } finally {
    await browser.close();
    server.proc.kill();
    const macroFile = path.join(ROOT, "macros", "e2e check.json");
    if (fs.existsSync(macroFile)) fs.unlinkSync(macroFile);
    if (fs.existsSync(backup)) fs.unlinkSync(backup);
    if (saved) fs.writeFileSync(backup, saved);
  }
}

main().catch((e) => { console.error(e.message || e); process.exit(1); });
