// Browser-level end-to-end smoke test for the VYRON-X dashboard.
// Launches an installed Chromium-based browser headlessly, drives it over the
// DevTools Protocol with Node's built-in WebSocket (no npm dependency) and
// checks login, live telemetry, command feedback, alerts, dead buttons,
// responsive layout, keyboard focus and reduced-motion behaviour.
import { spawn } from "node:child_process";
import fs from "node:fs";
import net from "node:net";
import os from "node:os";
import path from "node:path";

const platformDir = path.resolve(
  path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1")),
  "..",
);
const token = "e2e-browser-token";
const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

function assert(condition, message) {
  if (!condition) throw new Error("ASSERTION FAILED: " + message);
}

function findBrowser() {
  const candidates = [
    process.env.CHROME_PATH,
    "C:/Program Files/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Google/Chrome/Application/chrome.exe",
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "C:/Program Files/Microsoft/Edge/Application/msedge.exe",
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
  ].filter(Boolean);
  for (const candidate of candidates) {
    try {
      if (fs.statSync(candidate).isFile()) return candidate;
    } catch {
      // try next path
    }
  }
  return "";
}

function freePort() {
  return new Promise((resolve, reject) => {
    const server = net.createServer();
    server.once("error", reject);
    server.listen(0, "127.0.0.1", () => {
      const { port } = server.address();
      server.close(() => resolve(port));
    });
  });
}

async function waitForHealth(base, timeoutMs = 15000) {
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(base + "/api/health");
      if (response.ok) return await response.json();
    } catch {
      // server not ready yet
    }
    await sleep(200);
  }
  throw new Error("dashboard server did not become healthy");
}

async function waitForDevTools(profileDir, timeoutMs = 20000) {
  const activePortFile = path.join(profileDir, "DevToolsActivePort");
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    try {
      const lines = fs.readFileSync(activePortFile, "utf8").trim().split(/\r?\n/);
      if (lines.length >= 2 && lines[0]) {
        return { port: Number(lines[0]), wsPath: lines[1] };
      }
    } catch {
      // browser is still starting
    }
    await sleep(150);
  }
  throw new Error("browser did not expose a DevTools endpoint");
}

class CdpClient {
  constructor(ws) {
    this.ws = ws;
    this.nextId = 1;
    this.pending = new Map();
    this.listeners = [];
    ws.onmessage = (event) => {
      const message = JSON.parse(event.data);
      if (message.id) {
        const entry = this.pending.get(message.id);
        if (!entry) return;
        this.pending.delete(message.id);
        if (message.error) entry.reject(new Error(message.error.message || "CDP error"));
        else entry.resolve(message.result);
        return;
      }
      for (const listener of this.listeners) listener(message);
    };
  }

  onEvent(listener) {
    this.listeners.push(listener);
  }

  send(method, params = {}, sessionId) {
    return new Promise((resolve, reject) => {
      const id = this.nextId++;
      this.pending.set(id, { resolve, reject });
      this.ws.send(JSON.stringify({ id, method, params, ...(sessionId ? { sessionId } : {}) }));
    });
  }
}

function connectWebSocket(url, timeoutMs = 10000) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(url);
    const timer = setTimeout(() => reject(new Error("WebSocket connect timeout")), timeoutMs);
    ws.onopen = () => { clearTimeout(timer); resolve(ws); };
    ws.onerror = () => { clearTimeout(timer); reject(new Error("WebSocket connect failed")); };
  });
}

async function main() {
  const browserPath = findBrowser();
  if (!browserPath) {
    console.log("E2E_BROWSER_SKIPPED: no Chromium-based browser found (set CHROME_PATH)");
    return;
  }

  const port = await freePort();
  const base = `http://127.0.0.1:${port}`;
  const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), "vyron-browser-"));
  const profileDir = path.join(tempDir, "profile");
  fs.mkdirSync(profileDir, { recursive: true });
  const python = process.env.PYTHON || "python";
  const server = spawn(
    python,
    ["-m", "vyron.server", "--host", "127.0.0.1", "--port", String(port)],
    {
      cwd: platformDir,
      env: {
        ...process.env,
        VYRON_DASHBOARD_TOKEN: token,
        VYRON_ARCHIVE_PATH: path.join(tempDir, "archive.sqlite3"),
        VYRON_MEDIA_DIR: path.join(tempDir, "media"),
        PYTHONUNBUFFERED: "1",
      },
      stdio: ["ignore", "pipe", "pipe"],
    },
  );
  let serverLogs = "";
  server.stdout.on("data", (data) => { serverLogs += data.toString(); });
  server.stderr.on("data", (data) => { serverLogs += data.toString(); });

  let browser = null;
  let cdp = null;
  try {
    const health = await waitForHealth(base);
    assert(health.ok === true, "health endpoint reports ok");

    browser = spawn(browserPath, [
      "--headless=new",
      "--disable-gpu",
      ...(process.env.CI ? ["--no-sandbox"] : []),
      "--no-first-run",
      "--no-default-browser-check",
      "--disable-extensions",
      "--disable-background-networking",
      "--disable-sync",
      "--mute-audio",
      "--remote-debugging-port=0",
      `--user-data-dir=${profileDir}`,
      "about:blank",
    ], { stdio: "ignore" });
    const devtools = await waitForDevTools(profileDir);
    const ws = await connectWebSocket(`ws://127.0.0.1:${devtools.port}${devtools.wsPath}`);
    cdp = new CdpClient(ws);

    const sessionId = await (async () => {
      const target = await cdp.send("Target.createTarget", { url: base + "/" });
      const attached = await cdp.send("Target.attachToTarget", {
        targetId: target.targetId,
        flatten: true,
      });
      return attached.sessionId;
    })();

    const exceptions = [];
    const consoleErrors = [];
    cdp.onEvent((message) => {
      if (message.sessionId !== sessionId) return;
      if (message.method === "Runtime.exceptionThrown") {
        const details = message.params.exceptionDetails;
        exceptions.push(details.exception?.description || details.text || "exception");
      } else if (message.method === "Log.entryAdded" && message.params.entry.level === "error") {
        consoleErrors.push(message.params.entry.text + " " + (message.params.entry.url || ""));
      } else if (message.method === "Runtime.consoleAPICalled" && message.params.type === "error") {
        consoleErrors.push(message.params.args.map((arg) => arg.value || arg.description || "").join(" "));
      }
    });
    await cdp.send("Page.enable", {}, sessionId);
    await cdp.send("Runtime.enable", {}, sessionId);
    await cdp.send("Log.enable", {}, sessionId);
    await cdp.send("DOM.enable", {}, sessionId);

    async function evaluate(expression, options = {}) {
      const result = await cdp.send("Runtime.evaluate", {
        expression,
        awaitPromise: options.awaitPromise !== false,
        returnByValue: options.returnByValue !== false,
        userGesture: true,
      }, sessionId);
      if (result.exceptionDetails) {
        throw new Error("evaluate failed: " + (result.exceptionDetails.exception?.description || result.exceptionDetails.text));
      }
      return result.result.value;
    }

    async function waitFor(expression, label, timeoutMs = 15000) {
      const deadline = Date.now() + timeoutMs;
      let last = null;
      while (Date.now() < deadline) {
        try {
          last = await evaluate(expression);
          if (last) return last;
        } catch (error) {
          last = error.message;
        }
        await sleep(150);
      }
      throw new Error(`timeout waiting for ${label} (last=${JSON.stringify(last)})`);
    }

    await waitFor(`document.readyState === "complete" && !!document.getElementById("token")`, "page load");

    // 1. Brand and key panels render.
    const brand = await evaluate(`(() => {
      const img = document.querySelector(".brand-mark");
      const title = document.title;
      return { title, complete: !!(img && img.complete), naturalWidth: img ? img.naturalWidth : 0,
               cards: document.querySelectorAll("section.card").length };
    })()`);
    assert(brand.complete && brand.naturalWidth > 0, "brand logo image loaded (naturalWidth > 0)");
    assert(brand.title.includes("VYRON-X"), "page title carries VYRON-X brand");
    assert(brand.cards >= 8, "dashboard panels rendered");

    // 2. Every visible enabled button has an event handler.
    const buttons = await evaluate(`(() => {
      const result = [];
      document.querySelectorAll("button").forEach((b, index) => {
        b.dataset.e2eIndex = String(index);
        const rect = b.getBoundingClientRect();
        const visible = rect.width > 0 && rect.height > 0;
        if (visible && !b.disabled) {
          result.push({ index, id: b.id || "", text: b.textContent.trim().slice(0, 32) });
        }
      });
      return result;
    })()`);
    const deadButtons = [];
    for (const button of buttons) {
      const object = await cdp.send("Runtime.evaluate", {
        expression: `document.querySelector('button[data-e2e-index="${button.index}"]')`,
        returnByValue: false,
      }, sessionId);
      const listeners = await cdp.send("DOMDebugger.getEventListeners", {
        objectId: object.result.objectId,
      }, sessionId);
      if (!listeners.listeners || listeners.listeners.length === 0) {
        deadButtons.push(button.id || button.text);
      }
    }
    assert(deadButtons.length === 0, "no dead enabled buttons: " + deadButtons.join(", "));

    // 3. Login through the real form and wait for SSE telemetry.
    const loginState = await evaluate(`(() => {
      const input = document.getElementById("token");
      input.focus();
      input.value = ${JSON.stringify(token)};
      const focused = document.activeElement === input;
      document.getElementById("connectBtn").click();
      return { focused };
    })()`);
    assert(loginState.focused, "token input receives keyboard focus");
    await waitFor(`document.getElementById("connChip").textContent === "online"`, "SSE online");
    await waitFor(`document.getElementById("tState").textContent !== "—"`, "live telemetry rendered");
    const initial = await evaluate(`(() => ({
      state: document.getElementById("tState").textContent,
      link: document.getElementById("linkChip").textContent,
      flame: document.getElementById("tFlame").textContent,
      gas: document.getElementById("tGas").textContent,
      alertHidden: document.getElementById("alertBanner").classList.contains("hidden"),
    }))()`);
    assert(initial.state && initial.state !== "—", "vehicle state is live from SSE");
    assert(initial.link.includes("simulated"), "link chip labels simulation honestly");
    assert(initial.flame === "clear" && initial.gas === "clear", "fire sensor tiles show live clear state");
    assert(initial.alertHidden, "alert banner starts hidden with no active alarm");

    // 4. Communications tiles load from real endpoints.
    await waitFor(`document.getElementById("commTelegram").textContent !== "—"`, "Telegram status tile");
    await waitFor(`document.getElementById("commCloud").textContent !== "—"`, "cloud status tile");
    const comms = await evaluate(`(() => ({
      telegram: document.getElementById("commTelegram").textContent,
      telegramWorker: document.getElementById("commTelegramWorker").textContent,
      whatsapp: document.getElementById("commWhatsApp").textContent,
      sim: document.getElementById("commSim").textContent,
      cloud: document.getElementById("commCloud").textContent,
    }))()`);
    assert(comms.telegram === "not configured", "Telegram status reports not configured without credentials");
    assert(comms.whatsapp === "not configured", "WhatsApp status reports not configured without credentials");
    assert(comms.sim === "not configured", "SIM800L status reports not configured without a backend");
    assert(comms.cloud.startsWith("local only"), "cloud status reports local-only without Supabase");

    // 5. Pump command is rejected by SafetyGate for unknown fire class; feedback is visible.
    await evaluate(`document.querySelector('[data-cmd="pump.on"]').click()`);
    await waitFor(`document.getElementById("cmdLog").textContent.includes("pump.on")`, "pump command feedback");
    const pumpLine = await evaluate(`(() => {
      const line = document.querySelector("#cmdLog .logline");
      return line ? line.textContent : "";
    })()`);
    assert(pumpLine.includes("pump.on") && pumpLine.includes("REJECTED"),
      "pump command shows real SafetyGate rejection");

    // 6. Pending lock disables conflicting actuation buttons and restores them.
    const lockCheck = await evaluate(`(() => {
      const diagnostic = document.querySelector('[data-cmd="system.diagnostics"]');
      diagnostic.click();
      const lockedNow = ["pump.on", "pump.off", "system.diagnostics", "modeManual", "modeAssisted", "nozzleSetBtn", "resetBtn"]
        .every((selector) => {
          const node = document.querySelector(selector.startsWith(".") ? selector : (selector.includes(".") ? '[data-cmd="' + selector + '"]' : "#" + selector));
          return node ? node.disabled : true;
        });
      return {
        lockedNow,
        busy: diagnostic.getAttribute("aria-busy"),
        label: diagnostic.textContent,
        estopDisabled: document.getElementById("estopBtn").disabled,
      };
    })()`);
    assert(lockCheck.lockedNow, "other actuation buttons are disabled while a command is pending");
    assert(lockCheck.busy === "true" && lockCheck.label === "Sending…", "pending button shows Sending… state");
    assert(lockCheck.estopDisabled === false, "E-stop stays enabled while another command is pending");
    await waitFor(`!document.querySelector('[data-cmd="system.diagnostics"]').disabled`, "pending lock release");

    // 7. Emergency stop is accepted and the alert banner announces it in text.
    await evaluate(`document.getElementById("estopBtn").click()`);
    await waitFor(`document.getElementById("tSafety").textContent === "E-STOP"`, "E-stop telemetry latch");
    await waitFor(`!document.getElementById("alertBanner").classList.contains("hidden")`, "alert banner shown");
    await waitFor(
      `(() => { const line = document.querySelector("#cmdLog .logline"); return !!line && line.textContent.includes("safety.estop") && line.textContent.includes("ACCEPTED"); })()`,
      "E-stop command acknowledgement in log");
    const stopState = await evaluate(`(() => ({
      banner: document.getElementById("alertBanner").textContent,
      role: document.getElementById("alertBanner").getAttribute("role"),
      live: document.getElementById("alertBanner").getAttribute("aria-live"),
      row: document.querySelector("#cmdLog .logline").textContent,
    }))()`);
    assert(stopState.banner.includes("Emergency stop latched"), "alert banner text names the emergency");
    assert(stopState.role === "alert" && stopState.live === "assertive", "alert banner is announced to assistive tech");
    assert(stopState.row.includes("safety.estop") && stopState.row.includes("ACCEPTED"),
      "E-stop command log shows the backend acknowledgement");

    // 8. Keyboard navigation: Tab moves focus to the next control.
    const focusFlow = await evaluate(`(() => {
      const token = document.getElementById("token");
      token.focus();
      return document.activeElement === token;
    })()`);
    assert(focusFlow, "focus can be set to the token input");
    await cdp.send("Input.dispatchKeyEvent", {
      type: "keyDown", key: "Tab", code: "Tab", windowsVirtualKeyCode: 9, nativeVirtualKeyCode: 9,
    }, sessionId);
    await cdp.send("Input.dispatchKeyEvent", {
      type: "keyUp", key: "Tab", code: "Tab", windowsVirtualKeyCode: 9, nativeVirtualKeyCode: 9,
    }, sessionId);
    await sleep(100);
    const nextFocus = await evaluate(`document.activeElement ? (document.activeElement.id || document.activeElement.tagName) : ""`);
    assert(nextFocus === "connectBtn", "Tab moves keyboard focus to the next control (got " + nextFocus + ")");

    // 9. Responsive layouts: desktop, tablet and mobile without horizontal overflow.
    const layouts = {};
    for (const [name, width, height, mobile] of [
      ["desktop", 1366, 900, false],
      ["tablet", 820, 1180, true],
      ["mobile", 390, 844, true],
    ]) {
      await cdp.send("Emulation.setDeviceMetricsOverride", {
        width, height, deviceScaleFactor: mobile ? 2 : 1, mobile,
      }, sessionId);
      await sleep(250);
      const metrics = await evaluate(`(() => {
        const root = document.documentElement;
        const joy = document.getElementById("joy").getBoundingClientRect();
        const stop = document.querySelector(".stop-btn").getBoundingClientRect();
        const estop = document.getElementById("estopBtn").getBoundingClientRect();
        return {
          scrollWidth: root.scrollWidth,
          innerWidth: window.innerWidth,
          joy: { left: Math.round(joy.left), right: Math.round(joy.right), width: Math.round(joy.width), height: Math.round(joy.height) },
          stop: { height: Math.round(stop.height), width: Math.round(stop.width) },
          estop: { height: Math.round(estop.height), width: Math.round(estop.width) },
        };
      })()`);
      assert(metrics.scrollWidth <= metrics.innerWidth + 1,
        `${name} layout has no horizontal overflow (${metrics.scrollWidth} > ${metrics.innerWidth})`);
      assert(metrics.joy.left >= 0 && metrics.joy.right <= metrics.innerWidth + 1,
        `${name} joystick stays inside the viewport`);
      assert(metrics.stop.height >= 36 && metrics.estop.height >= 36,
        `${name} stop controls keep touch-friendly height`);
      layouts[name] = metrics;
    }
    await cdp.send("Emulation.clearDeviceMetricsOverride", {}, sessionId);

    // 10. Reduced-motion media query removes long animations.
    await cdp.send("Emulation.setEmulatedMedia", {
      features: [{ name: "prefers-reduced-motion", value: "reduce" }],
    }, sessionId);
    await sleep(150);
    const motion = await evaluate(`(() => {
      const matches = matchMedia("(prefers-reduced-motion: reduce)").matches;
      const durations = [".card", ".btn", ".chip"].map((selector) => {
        const node = document.querySelector(selector);
        if (!node) return null;
        const style = getComputedStyle(node);
        return { selector, animation: style.animationDuration, transition: style.transitionDuration };
      });
      return { matches, durations };
    })()`);
    assert(motion.matches, "reduced-motion media query is active in emulation");
    const toSeconds = (value) => Math.max(...String(value).split(",").map((part) => {
      const text = part.trim();
      return text.endsWith("ms") ? parseFloat(text) / 1000 : parseFloat(text);
    }));
    for (const entry of motion.durations) {
      if (!entry) continue;
      assert(toSeconds(entry.animation) <= 0.001, `reduced-motion disables animation on ${entry.selector} (${entry.animation})`);
      assert(toSeconds(entry.transition) <= 0.001, `reduced-motion disables transitions on ${entry.selector} (${entry.transition})`);
    }
    await cdp.send("Emulation.setEmulatedMedia", { features: [] }, sessionId);

    assert(!serverLogs.includes("background integration error"),
      "server background poll loop did not throw");
    assert(serverLogs.includes("VYRON-X AI dashboard"), "real dashboard server was used");
    assert(exceptions.length === 0, "no uncaught page exceptions: " + exceptions.join(" | "));
    // The page probes /api/session once on load to restore an existing session;
    // a 401 there means "no session yet" and is the only expected network error.
    const expectedProbes = consoleErrors.filter((entry) =>
      entry.includes("401 (Unauthorized)") && entry.includes("/api/session"));
    const unexpectedErrors = consoleErrors.filter((entry) => !expectedProbes.includes(entry));
    assert(unexpectedErrors.length === 0, "no unexpected page error logs: " + unexpectedErrors.join(" | "));

    console.log("E2E_BROWSER_OK: " + JSON.stringify({
      browser: path.basename(browserPath),
      buttonsChecked: buttons.length,
      initial, comms, layouts,
      reducedMotion: motion.durations,
    }));
  } catch (error) {
    if (serverLogs) console.error("--- server logs ---\n" + serverLogs);
    throw error;
  } finally {
    try { if (cdp) await cdp.send("Browser.close"); } catch { /* already gone */ }
    try { if (browser) browser.kill(); } catch { /* already gone */ }
    try { server.kill(); } catch { /* already gone */ }
    await sleep(400);
    for (let attempt = 0; attempt < 6; attempt += 1) {
      try {
        fs.rmSync(tempDir, { recursive: true, force: true });
        break;
      } catch {
        await sleep(250);
      }
    }
  }
}

main().catch((error) => {
  console.error("E2E_BROWSER_FAILED: " + error.message);
  process.exitCode = 1;
});
