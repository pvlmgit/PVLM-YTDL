#!/usr/bin/env node
"use strict";

const { spawn, spawnSync } = require("child_process");
const fs = require("fs");
const os = require("os");
const path = require("path");

const pkgRoot = path.resolve(__dirname, "..");
const pkg = require(path.join(pkgRoot, "package.json"));

async function checkFreshVersion() {
  if (process.env.PVLM_FRESH === "1") return;
  // Skip auto-update when running via npm link / local repo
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
  } catch (_) {
    // Offline or timeout — continue with current version
  }
}

function printHelp() {
  console.log(`
PVLM YouTube Downloader (${pkg.version})

Usage:
  npx pvlmytdl [url] [options]
  pvlmytdl [url] [options]

Options:
  --web               Launch the browser Web UI instead of the Terminal UI
  -p, --port <port>   Port for --web server (default: 5000)
  --no-open           Do not open browser automatically (with --web)
  -h, --help          Show this help message
  -v, --version       Show version number
`);
}

const args = process.argv.slice(2);
let port = "5000";
let noOpen = false;
let webMode = false;
let targetUrl = null;

for (let i = 0; i < args.length; i++) {
  const arg = args[i];
  if (arg === "-h" || arg === "--help") {
    printHelp();
    process.exit(0);
  } else if (arg === "-v" || arg === "--version") {
    console.log(pkg.version);
    process.exit(0);
  } else if (arg === "--web") {
    webMode = true;
  } else if (arg === "--no-open") {
    noOpen = true;
  } else if (arg === "-p" || arg === "--port") {
    const next = args[i + 1];
    if (!next || !/^\d+$/.test(next)) {
      console.error("Error: --port requires a valid port number.");
      process.exit(1);
    }
    port = next;
    webMode = true;
    i++;
  } else if (arg.startsWith("--port=")) {
    const val = arg.split("=")[1];
    if (!/^\d+$/.test(val)) {
      console.error("Error: --port requires a valid port number.");
      process.exit(1);
    }
    port = val;
    webMode = true;
  } else if (!arg.startsWith("-")) {
    targetUrl = arg;
  } else {
    console.error(`Unknown option: ${arg}`);
    printHelp();
    process.exit(1);
  }
}

function getVenvPython(venvDir) {
  return process.platform === "win32"
    ? path.join(venvDir, "Scripts", "python.exe")
    : path.join(venvDir, "bin", "python");
}

function findSystemPython() {
  const candidates =
    process.platform === "win32"
      ? [
          ["py", ["-3"]],
          ["python", []],
          ["python3", []],
        ]
      : [
          ["python3", []],
          ["python", []],
        ];

  for (const [cmd, prefixArgs] of candidates) {
    const res = spawnSync(cmd, [...prefixArgs, "--version"], { stdio: "ignore" });
    if (res.status === 0) {
      return { cmd, prefixArgs };
    }
  }
  return null;
}

function isTermux() {
  return Boolean(process.env.TERMUX_VERSION || fs.existsSync("/data/data/com.termux"));
}

function ensureTermuxSetup() {
  if (!isTermux()) return;

  // 1. Ensure shared storage (/sdcard/Download) is accessible
  let storageOk = false;
  try {
    fs.accessSync("/sdcard/Download", fs.constants.W_OK);
    storageOk = true;
  } catch (_) {}

  if (!storageOk) {
    console.log("Requesting Android storage permission (tap Allow if prompted)...");
    spawnSync("termux-setup-storage", [], { stdio: "inherit" });
  }

  // 2. Ensure python and ffmpeg are installed in Termux
  const missing = [];
  if (!findSystemPython()) missing.push("python");
  const hasFfmpeg = spawnSync("ffmpeg", ["-version"], { stdio: "ignore" }).status === 0;
  if (!hasFfmpeg) missing.push("ffmpeg");

  if (missing.length > 0) {
    console.log(`Installing missing Termux package(s): ${missing.join(", ")}...`);
    spawnSync("pkg", ["install", "-y", ...missing], { stdio: "inherit" });
  }
}

function ensurePython() {
  ensureTermuxSetup();

  // 1. Prefer project-local .venv (when running from repo / npm link)
  const localVenvPy = getVenvPython(path.join(pkgRoot, ".venv"));
  if (fs.existsSync(localVenvPy)) {
    return localVenvPy;
  }

  // 2. Otherwise use a persistent user-level venv (~/.pvlmytdl/venv)
  const userVenvDir = path.join(os.homedir(), ".pvlmytdl", "venv");
  const userVenvPy = getVenvPython(userVenvDir);
  const stampFile = path.join(userVenvDir, ".pvlm_version");
  if (fs.existsSync(userVenvPy)) {
    const prevVer = fs.existsSync(stampFile) ? fs.readFileSync(stampFile, "utf8").trim() : "";
    if (prevVer !== pkg.version) {
      const reqFile = path.join(pkgRoot, "requirements.txt");
      spawnSync(userVenvPy, ["-m", "pip", "install", "--quiet", "--upgrade", "-r", reqFile], { stdio: "inherit" });
      try { fs.writeFileSync(stampFile, pkg.version); } catch (_) {}
    }
    return userVenvPy;
  }

  const sysPy = findSystemPython();
  if (!sysPy) {
    console.error(
      "Error: Python 3 is required to run PVLM YouTube Downloader, but was not found on PATH."
    );
    process.exit(1);
  }

  console.log("Setting up Python environment for pvlmytdl (first run)...");
  fs.mkdirSync(path.dirname(userVenvDir), { recursive: true });

  const createVenv = spawnSync(
    sysPy.cmd,
    [...sysPy.prefixArgs, "-m", "venv", userVenvDir],
    { stdio: "inherit" }
  );
  if (createVenv.status !== 0 || !fs.existsSync(userVenvPy)) {
    console.error("Error: Failed to create Python virtual environment.");
    process.exit(1);
  }

  const reqFile = path.join(pkgRoot, "requirements.txt");
  const installDeps = spawnSync(
    userVenvPy,
    ["-m", "pip", "install", "--quiet", "-r", reqFile],
    { stdio: "inherit" }
  );
  if (installDeps.status !== 0) {
    console.error("Error: Failed to install Python dependencies.");
    process.exit(1);
  }

  try { fs.writeFileSync(stampFile, pkg.version); } catch (_) {}
  return userVenvPy;
}

(async () => {
  await checkFreshVersion();

  const pythonExe = ensurePython();
  const entryScript = path.join(pkgRoot, webMode ? "app.py" : "tui.py");
  const scriptArgs = [entryScript];
  if (!webMode && targetUrl) {
    scriptArgs.push(targetUrl);
  }

  const env = {
    ...process.env,
    PVLM_PORT: port,
    PVLM_NO_OPEN: noOpen ? "1" : "0",
  };

  const child = spawn(pythonExe, scriptArgs, {
    cwd: pkgRoot,
    env,
    stdio: "inherit",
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
