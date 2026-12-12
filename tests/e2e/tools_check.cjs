// Browser check of the template capture/test tools (fake mode). Run: node tests/e2e/tools_check.cjs
const fs = require("fs");
const path = require("path");
const { chromium } = require("playwright");
const { ROOT, startServer, assert } = require("./common.cjs");

const RED_BOX = { x: 100, y: 100, w: 120, h: 80 }; // blockmacro/env.py FAKE_RED_BOX

async function main() {
  const autosave = path.join(ROOT, "macros", "_autosave.json");
  const savedAutosave = fs.existsSync(autosave) ? fs.readFileSync(autosave) : null;
  const tpl = path.join(ROOT, "templates", "빨간 상자.png");
  const server = await startServer(8798);
  const browser = await chromium.launch();
  const errors = [];
  try {
    const page = await browser.newPage({ viewport: { width: 1600, height: 1000 } });
    page.on("pageerror", (e) => errors.push(String(e)));
    page.on("response", (r) => { if (r.status() >= 400 && !r.url().includes("/api/")) errors.push(r.status() + " " + r.url()); });
    await page.goto(server.url);
    await page.waitForFunction(() => window.bm && window.bm.ready);
    await page.selectOption("#window-select", "Fake Game");

    // capture happens immediately (no countdown): drag a box over the red box, name it in Korean, save
    await page.click("#capture-btn");
    const img = page.locator("#capture-img");
    await img.waitFor({ timeout: 1500 });
    await page.waitForFunction(() => document.getElementById("capture-img").naturalWidth === 1280);
    const box = await img.boundingBox();
    await page.mouse.move(box.x + RED_BOX.x, box.y + RED_BOX.y);
    await page.mouse.down();
    await page.mouse.move(box.x + RED_BOX.x + 60, box.y + RED_BOX.y + 40, { steps: 3 });
    await page.mouse.move(box.x + RED_BOX.x + RED_BOX.w, box.y + RED_BOX.y + RED_BOX.h, { steps: 3 });
    await page.mouse.up();
    const sel = await page.textContent("#sel-info");
    assert(sel.includes("120 x 80"), "selection is 120 x 80 (got " + sel + ")");
    await page.fill("#tpl-name", "bad/name");
    await page.click("#tpl-save");
    await page.waitForFunction(() => document.getElementById("tpl-error").textContent.length > 0);
    await page.fill("#tpl-name", "빨간 상자");
    await page.click("#tpl-save");
    await page.waitForFunction(() => bm.templateNames.includes("빨간 상자"));
    assert(await page.isHidden("#modal"), "modal closed after save");
    assert(fs.existsSync(tpl), "template file written");

    // the Image block dropdown offers it
    const opts = await page.evaluate(() => {
      const b = bm.workspace.newBlock("image_found");
      const o = b.getField("TEMPLATE").getOptions().map((x) => x[1]);
      b.dispose();
      return o;
    });
    assert(opts.includes("빨간 상자"), "dropdown lists the Korean name (got " + opts + ")");

    // test: finds it at the right place
    await page.click("#test-btn");
    await page.selectOption("#test-name", "빨간 상자");
    await page.click("#test-run");
    await page.waitForFunction(() => /score/.test(document.getElementById("test-result").textContent));
    const result = await page.textContent("#test-result");
    assert(/found/.test(result) && !/below/.test(result), "test result found (got " + result + ")");
    const mb = await page.evaluate(() => {
      const m = document.querySelector(".match-box");
      return m && [parseInt(m.style.left), parseInt(m.style.top), parseInt(m.style.width), parseInt(m.style.height)];
    });
    assert(JSON.stringify(mb) === JSON.stringify([100, 100, 120, 80]), "match box drawn at the red box (got " + mb + ")");
    await page.keyboard.press("Escape");
    assert(await page.isHidden("#modal"), "Escape closes the modal");

    // capture without a target window shows a clear message
    await page.selectOption("#window-select", "");
    await page.click("#capture-btn");
    await page.waitForFunction(() => [...document.querySelectorAll("#log .line.error")].some((l) => /Pick a target window/.test(l.textContent)));

    assert(errors.length === 0, "no page errors: " + errors.join(" | "));
    console.log("OK");
  } finally {
    await browser.close();
    server.proc.kill();
    if (fs.existsSync(tpl)) fs.unlinkSync(tpl);
    if (fs.existsSync(autosave)) fs.unlinkSync(autosave);
    if (savedAutosave) fs.writeFileSync(autosave, savedAutosave);
  }
}

main().catch((e) => { console.error(e.message || e); process.exit(1); });
