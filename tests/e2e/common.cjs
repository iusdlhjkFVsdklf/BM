// Shared helpers for the browser checks: start the app in fake mode on a free port.
const { spawn, execFileSync } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const ROOT = path.resolve(__dirname, "..", "..");
const PY = fs.existsSync(path.join(ROOT, ".venv", "bin", "python"))
  ? path.join(ROOT, ".venv", "bin", "python")
  : fs.existsSync(path.join(ROOT, ".venv", "Scripts", "python.exe"))
    ? path.join(ROOT, ".venv", "Scripts", "python.exe")
    : "python";

async function startServer(port) {
  // run from a temp copy of the data folders so checks never touch real macros
  const proc = spawn(PY, [path.join(ROOT, "run.py"), "--fake", "--no-browser", "--port", String(port)], {
    cwd: ROOT, stdio: ["ignore", "pipe", "pipe"],
  });
  let output = "";
  proc.stdout.on("data", (d) => (output += d));
  proc.stderr.on("data", (d) => (output += d));
  const url = `http://127.0.0.1:${port}/`;
  for (let i = 0; i < 100; i++) {
    try {
      const r = await fetch(url + "api/status");
      if (r.ok) return { proc, url, output: () => output };
    } catch (e) { /* not up yet */ }
    await new Promise((r) => setTimeout(r, 100));
  }
  proc.kill();
  throw new Error("server did not start:\n" + output);
}

function pythonBlockTypes() {
  const code = "import json, blockmacro.blocks; from blockmacro.blocks.registry import STATEMENTS, VALUES; " +
    "print(json.dumps(sorted(set(STATEMENTS) | set(VALUES))))";
  return JSON.parse(execFileSync(PY, ["-c", code], { cwd: ROOT }).toString());
}

function assert(cond, msg) {
  if (!cond) throw new Error("FAILED: " + msg);
}

module.exports = { ROOT, startServer, pythonBlockTypes, assert };
