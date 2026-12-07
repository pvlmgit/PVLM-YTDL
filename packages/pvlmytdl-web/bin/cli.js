#!/usr/bin/env node
"use strict";

const { spawn } = require("child_process");
const fs = require("fs");
const path = require("path");

const pkgRoot = path.resolve(__dirname, "..");
const pkg = require(path.join(pkgRoot, "package.json"));

async function checkFreshVersion() {
  if (process.env.PVLM_FRESH === "1") return;
  try {
    if (fs.lstatSync(pkgRoot).isSymbolicLink() || fs.existsSync(path.join(pkgRoot, ".git"))) {
      return;
    }
  } catch (_) {}

  try {
    const res = await fetch(`https://registry.npmjs.org/${pkg.name}/latest`, {
      signal: AbortSignal.timeout(2000),
    });
    if (!res.ok) return;
    const data = await res.json();
    if (data && data.version && data.version !== pkg.version) {
      console.log(`Updating ${pkg.name} ${pkg.version} -> ${data.version}...`);
      const npxCmd = process.platform === "win32" ? "npx.cmd" : "npx";
      const child = spawn(npxCmd, ["--yes", `${pkg.name}@${data.version}`, ...process.argv.slice(2)], {
        stdio: "inherit",
        env: { ...process.env, PVLM_FRESH: "1" },
      });
      child.on("exit", (code) => process.exit(code ?? 0));
      await new Promise(() => {});
    }
  } catch (_) {}
}

(async () => {
  await checkFreshVersion();

  const cliPath = require.resolve("pvlmytdl/bin/cli.js");
  const child = spawn(process.execPath, [cliPath, "--web", ...process.argv.slice(2)], {
    stdio: "inherit",
    env: { ...process.env, PVLM_FRESH: "1" },
  });

  for (const sig of ["SIGINT", "SIGTERM"]) {
    process.on(sig, () => {
      if (!child.killed) {
        child.kill(sig);
      }
    });
  }

  child.on("exit", (code) => {
    process.exit(code ?? 0);
  });
})();
