// Browser check of the Manage window (fake mode). Run: node tests/e2e/manage_check.cjs
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { ROOT, startServer, assert } = require("./common.cjs");

const RED_BOX = { x: 100, y: 100, w: 120, h: 80 }; // blockmacro/env.py FAKE_RED_BOX
const T1 = "e2e 상자";
const T2 = "e2e 상자2";
const M1 = "e2e 매크로";
const M2 = "e2e 매크로 copy";
const M3 = "e2e 둘";

function trashFiles(kind, prefix) {
  const dir = path.join(ROOT, "trash", kind);
  return fs.existsSync(dir) ? fs.readdirSync(dir).filter((f) => f.startsWith(prefix + " ")) : [];
}

async function capture(page, name) {
  await page.click("#capture-btn");
  await cropAndSave(page, name);
}

// The cropper is open: drag a box over the red box and save (name null = keep what is filled in).
async function cropAndSave(page, name) {
  const img = page.locator("#capture-img");
  await img.waitFor({ timeout: 1500 });
  await page.waitForFunction(() => document.getElementById("capture-img").naturalWidth === 1280);
  const box = await img.boundingBox();
  await page.mouse.move(box.x + RED_BOX.x, box.y + RED_BOX.y);
  await page.mouse.down();
  await page.mouse.move(box.x + RED_BOX.x + RED_BOX.w, box.y + RED_BOX.y + RED_BOX.h, { steps: 3 });
  await page.mouse.up();
  if (name !== null) await page.fill("#tpl-name", name);
  await page.click("#tpl-save");
  await page.waitForFunction(() => document.getElementById("modal").classList.contains("hidden"));
}

async function main() {
  const autosave = path.join(ROOT, "macros", "_autosave.json");
  const savedAutosave = fs.existsSync(autosave) ? fs.readFileSync(autosave) : null;
  const trashBefore = {
    templates: new Set([...trashFiles("templates", T1), ...trashFiles("templates", T2)]),
    macros: new Set([...trashFiles("macros", M1), ...trashFiles("macros", M2), ...trashFiles("macros", M3)]),
  };
  const server = await startServer(8797);
  const browser = await chromium.launch();
  const errors = [];
  const answers = []; // values for prompt() dialogs, in order
  const dialogs = [];
  try {
    const page = await browser.newPage({ viewport: { width: 1400, height: 860 } });
    page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
    page.on("pageerror", (e) => errors.push(String(e)));
    page.on("dialog", (d) => {
      dialogs.push(d.type() + ": " + d.message());
      d.accept(d.type() === "prompt" ? answers.shift() : undefined);
    });
    await page.goto(server.url);
    await page.waitForFunction(() => window.bm && window.bm.ready);
    await page.selectOption("#window-select", "Fake Game");

    // a template, used by a block in the open workspace
    await capture(page, T1);
    await page.waitForFunction((n) => bm.templateNames.includes(n), T1);
    await page.evaluate((n) => {
      bm.workspace.clear();
      Blockly.serialization.workspaces.load({ blocks: { languageVersion: 0, blocks: [{
        type: "macro_start", x: 40, y: 40, inputs: { DO: { block: {
          type: "image_click", id: "clk", fields: { TEMPLATE: n } } } } }] } }, bm.workspace);
    }, T1);

    // Manage → Templates: card with size
    await page.click("#manage-btn");
    const card = page.locator(".tpl-card", { hasText: T1 });
    await card.waitFor({ timeout: 2000 });
    assert((await card.textContent()).includes("120 × 80"), "card shows the size");
    await page.screenshot({ path: path.join(ROOT, ".superpowers", "manage-window.png") });

    // Rename: file renamed, the open block follows
    answers.push(T2);
    await card.locator("button", { hasText: "Rename" }).click();
    await page.locator(".tpl-card", { hasText: T2 }).waitFor({ timeout: 2000 });
    assert(fs.existsSync(path.join(ROOT, "templates", T2 + ".png")), "renamed file exists");
    assert(!fs.existsSync(path.join(ROOT, "templates", T1 + ".png")), "old file gone");
    const field = await page.evaluate(() => bm.workspace.getBlockById("clk").getFieldValue("TEMPLATE"));
    assert(field === T2, "open block uses the new name (got " + field + ")");
    const afterUndo = await page.evaluate(() => { bm.workspace.undo(false); return bm.workspace.getBlockById("clk").getFieldValue("TEMPLATE"); });
    assert(afterUndo === T2, "Ctrl+Z does not bring back the old template name (got " + afterUndo + ")");
    await page.waitForTimeout(700);
    const saved = JSON.parse(fs.readFileSync(autosave, "utf8"));
    assert(JSON.stringify(saved).includes(JSON.stringify(T2)) && !JSON.stringify(saved).includes(JSON.stringify(T1)),
      "autosave on disk uses the new name");

    // Re-capture keeps the name and doesn't ask "replace?"
    const before = dialogs.length;
    await page.locator(".tpl-card", { hasText: T2 }).locator("button", { hasText: "Re-capture" }).click();
    await page.locator("#capture-img").waitFor({ timeout: 1500 });
    assert((await page.inputValue("#tpl-name")) === T2, "re-capture fills in the name");
    await cropAndSave(page, null);
    assert(dialogs.length === before, "no replace question on re-capture: " + dialogs.slice(before));

    // Delete: asks, goes to trash
    await page.click("#manage-btn");
    await page.locator(".tpl-card", { hasText: T2 }).locator("button", { hasText: "Delete" }).click();
    await page.waitForFunction((n) => ![...document.querySelectorAll(".tpl-card")].some((c) => c.textContent.includes(n)), T2);
    assert(!fs.existsSync(path.join(ROOT, "templates", T2 + ".png")), "template file removed");
    assert(trashFiles("templates", T2).some((f) => !trashBefore.templates.has(f)), "template is in trash");
    assert(dialogs.some((d) => d.startsWith("confirm") && d.includes(T2)), "delete asked first");
    await page.keyboard.press("Escape");

    // Macros: save as, duplicate, rename, delete
    answers.push(M1);
    await page.click("#save-btn");
    await page.waitForFunction((n) => [...document.querySelectorAll("#load-select option")].some((o) => o.value === n), M1);
    await page.click("#manage-btn");
    await page.click("#manage-tab-macros");
    const row = (n) => page.locator(".macro-row", { has: page.locator(".macro-name", { hasText: new RegExp("^" + n + "$") }) });
    await row(M1).waitFor({ timeout: 2000 });
    answers.push(M2);
    await row(M1).locator("button", { hasText: "Duplicate" }).click();
    await row(M2).waitFor({ timeout: 2000 });
    answers.push(M3);
    await row(M2).locator("button", { hasText: "Rename" }).click();
    await row(M3).waitFor({ timeout: 2000 });
    assert(fs.existsSync(path.join(ROOT, "macros", M3 + ".json")), "renamed macro file exists");
    await row(M3).locator("button", { hasText: "Delete" }).click();
    await row(M1).locator("button", { hasText: "Delete" }).click();
    await page.waitForFunction(() => ![...document.querySelectorAll(".macro-name")].some((n) => n.textContent.startsWith("e2e")));
    for (const n of [M1, M2, M3]) assert(!fs.existsSync(path.join(ROOT, "macros", n + ".json")), n + " removed");
    const opts = await page.$$eval("#load-select option", (os) => os.map((o) => o.value));
    assert(!opts.some((o) => o.startsWith("e2e")), "Load list refreshed");

    // Save as onto an existing name asks first
    answers.push(M1);
    await page.keyboard.press("Escape");
    await page.click("#save-btn");
    await page.waitForFunction((n) => [...document.querySelectorAll("#load-select option")].some((o) => o.value === n), M1);
    const asked = dialogs.length;
    answers.push(M1);
    await page.click("#save-btn");
    await page.waitForTimeout(500);
    assert(dialogs.slice(asked).some((d) => d.startsWith("confirm") && d.includes(M1)), "save as asks before replacing");
    // ...also when only the letter case differs (one file on Windows)
    const asked2 = dialogs.length;
    answers.push("E2E 매크로");
    await page.click("#save-btn");
    await page.waitForTimeout(500);
    assert(dialogs.slice(asked2).some((d) => d.startsWith("confirm")), "save as asks when only the case differs");

    const real = errors.filter((e) => !e.startsWith("Failed to load resource"));
    assert(real.length === 0, "no console errors: " + real.join(" | "));
    console.log("OK");
  } finally {
    await browser.close();
    server.proc.kill();
    for (const n of [T1, T2]) {
      const f = path.join(ROOT, "templates", n + ".png");
      if (fs.existsSync(f)) fs.unlinkSync(f);
    }
    for (const n of [M1, M2, M3, "E2E 매크로"]) {
      const f = path.join(ROOT, "macros", n + ".json");
      if (fs.existsSync(f)) fs.unlinkSync(f);
    }
    for (const kind of ["templates", "macros"]) {
      for (const p of [T1, T2, M1, M2, M3]) {
        for (const f of trashFiles(kind, p)) if (!trashBefore[kind].has(f)) fs.unlinkSync(path.join(ROOT, "trash", kind, f));
      }
    }
    if (fs.existsSync(autosave)) fs.unlinkSync(autosave);
    if (savedAutosave) fs.writeFileSync(autosave, savedAutosave);
  }
}

main().catch((e) => { console.error(e.message || e); process.exit(1); });
