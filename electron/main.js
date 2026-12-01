const { app, BrowserWindow, shell } = require("electron");
const { spawn, execFile } = require("child_process");
const fs = require("fs");
const http = require("http");
const path = require("path");

const BACKEND_HOST = "127.0.0.1";
const BACKEND_PORT = 8000;
const HEALTH_URL = `http://${BACKEND_HOST}:${BACKEND_PORT}/api/health`;
const IS_DEV = process.env.NODE_ENV === "development" || Boolean(process.env.VITE_DEV_SERVER_URL);

let mainWindow = null;
let backendProcess = null;

function resolveBackendDir() {
  if (app.isPackaged) {
    return path.join(process.resourcesPath, "backend");
  }
  return path.join(__dirname, "..", "backend");
}

function resolvePythonExecutable(backendDir) {
  if (process.env.VOXAKH_PYTHON && fs.existsSync(process.env.VOXAKH_PYTHON)) {
    return process.env.VOXAKH_PYTHON;
  }

  const venvCandidates = [
    path.join(backendDir, ".venv", "Scripts", "python.exe"),
    path.join(backendDir, "venv", "Scripts", "python.exe"),
    path.join(backendDir, ".venv", "bin", "python"),
  ];
  for (const candidate of venvCandidates) {
    if (fs.existsSync(candidate)) {
      return candidate;
    }
  }

  if (process.platform === "win32") {
    const localAppData = process.env.LOCALAPPDATA || "";
    const winPython = path.join(
      localAppData,
      "Programs",
      "Python",
      "Python312",
      "python.exe"
    );
    if (fs.existsSync(winPython)) {
      return winPython;
    }
  }

  return process.platform === "win32" ? "python" : "python3";
}

function waitForBackendHealth(timeoutMs = 30000) {
  const started = Date.now();
  return new Promise((resolve, reject) => {
    const ping = () => {
      const req = http.get(HEALTH_URL, (res) => {
        res.resume();
        if (res.statusCode === 200) {
          resolve();
        } else if (Date.now() - started > timeoutMs) {
          reject(new Error(`Backend health returned HTTP ${res.statusCode}`));
        } else {
          setTimeout(ping, 400);
        }
      });
      req.on("error", () => {
        if (Date.now() - started > timeoutMs) {
          reject(new Error("Timed out waiting for VoxaKH FastAPI backend."));
        } else {
          setTimeout(ping, 400);
        }
      });
    };
    ping();
  });
}

function startBackend() {
  const backendDir = resolveBackendDir();
  const pythonBin = resolvePythonExecutable(backendDir);

  const args = [
    "-m",
    "uvicorn",
    "app.main:app",
    "--host",
    BACKEND_HOST,
    "--port",
    String(BACKEND_PORT),
  ];

  backendProcess = spawn(pythonBin, args, {
    cwd: backendDir,
    env: { ...process.env, PYTHONUNBUFFERED: "1" },
    stdio: IS_DEV ? "inherit" : "pipe",
    windowsHide: true,
  });

  backendProcess.on("error", (err) => {
    console.error("[VoxaKH Backend] Failed to spawn Python backend:", err);
  });
}

function stopBackend() {
  if (!backendProcess || backendProcess.killed) return;
  const pid = backendProcess.pid;
  backendProcess = null;

  if (!pid) return;
  if (process.platform === "win32") {
    execFile("taskkill", ["/pid", String(pid), "/T", "/F"], () => {});
  } else {
    try {
      process.kill(pid, "SIGTERM");
    } catch {
      // Ignore if already exited
    }
  }
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1420,
    height: 900,
    minWidth: 1100,
    minHeight: 720,
    backgroundColor: "#121417",
    title: "VoxaKH Studio — AI Drama Dubbing & Recap Studio",
    autoHideMenuBar: true,
    webPreferences: {
      preload: path.join(__dirname, "preload.js"),
      contextIsolation: true,
      nodeIntegration: false,
    },
  });

  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url);
    return { action: "deny" };
  });

  const targetUrl =
    process.env.VITE_DEV_SERVER_URL || `http://${BACKEND_HOST}:${BACKEND_PORT}`;
  mainWindow.loadURL(targetUrl);

  mainWindow.on("closed", () => {
    mainWindow = null;
  });
}

app.whenReady().then(async () => {
  startBackend();
  try {
    await waitForBackendHealth(30000);
  } catch (err) {
    console.error("[VoxaKH Electron]", err.message);
  }
  createWindow();

  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });
});

app.on("before-quit", () => {
  stopBackend();
});

app.on("window-all-closed", () => {
  stopBackend();
  if (process.platform !== "darwin") {
    app.quit();
  }
});
