// End-to-end HTTP workflow smoke test for the VYRON-X dashboard API.
// Runs the real Python dashboard server (simulation device link) and drives
// the same login -> telemetry -> command -> safety rejection -> E-stop flow
// the browser dashboard uses. No browser engine or npm dependency is required.
import { spawn } from "node:child_process";
import net from "node:net";
import os from "node:os";
import path from "node:path";
import fs from "node:fs";

const platformDir = path.resolve(path.dirname(new URL(import.meta.url).pathname.replace(/^\/([A-Za-z]:)/, "$1")), "..");
const token = "e2e-smoke-token";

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
    await new Promise((resolve) => setTimeout(resolve, 200));
  }
  throw new Error("dashboard server did not become healthy");
}

function assert(condition, message) {
  if (!condition) throw new Error("ASSERTION FAILED: " + message);
}

async function main() {
  const port = await freePort();
  const base = `http://127.0.0.1:${port}`;
  const tempDir = fs.mkdtempSync(path.join(os.tmpdir(), "vyron-e2e-"));
  const python = process.env.PYTHON || "python";
  const child = spawn(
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
    }
  );
  let logs = "";
  child.stdout.on("data", (data) => { logs += data.toString(); });
  child.stderr.on("data", (data) => { logs += data.toString(); });

  try {
    const health = await waitForHealth(base);
    assert(health.ok === true, "health endpoint reports ok");
    assert(health.device_link === "simulated", "smoke test uses the simulated device link");

    const origin = base;
    const login = await fetch(base + "/api/session", {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-VYRON-Token": token,
        Origin: origin,
      },
      body: "{}",
    });
    assert(login.status === 200, "login returns 200, got " + login.status);
    const cookieHeader = login.headers.get("set-cookie") || "";
    assert(cookieHeader.includes("HttpOnly"), "session cookie is HttpOnly");
    const cookie = cookieHeader.split(";", 1)[0];
    const { csrf_token: csrf } = await login.json();

    const authHeaders = {
      "Content-Type": "application/json",
      Cookie: cookie,
      Origin: origin,
      "X-VYRON-CSRF": csrf,
    };

    const stateResponse = await fetch(base + "/api/state", { headers: { Cookie: cookie } });
    assert(stateResponse.status === 200, "state endpoint returns 200");
    const state = await stateResponse.json();
    assert(state.telemetry && state.telemetry.simulated === true, "telemetry is clearly simulated");
    assert(state.safety && state.safety.gate === "active", "safety gate is reported active");

    async function command(payload) {
      const response = await fetch(base + "/api/command", {
        method: "POST",
        headers: authHeaders,
        body: JSON.stringify(payload),
      });
      assert(response.status === 200, "command endpoint returns 200");
      return response.json();
    }

    let ack = await command({ type: "motion.forward", args: { speed: 40 }, command_id: "e2e-1" });
    assert(ack.accepted === true, "motion.forward accepted in simulation");
    assert(ack.command_id === "e2e-1", "ack echoes the correlation id");

    ack = await command({ type: "pump.on", args: {}, command_id: "e2e-2" });
    assert(ack.accepted === false && ack.reason === "PUMP_BLOCKED",
      "pump.on blocked while fire class is unknown");

    const sim = await fetch(base + "/api/sim", {
      method: "POST",
      headers: authHeaders,
      body: JSON.stringify({ field: "fire_class", value: "A" }),
    });
    assert(sim.status === 200, "simulation control accepted");

    ack = await command({ type: "pump.on", args: {}, command_id: "e2e-3" });
    assert(ack.accepted === true, "pump.on accepted for confirmed class A");

    ack = await command({ type: "mode.set", args: { mode: "autonomous" }, command_id: "e2e-4" });
    assert(ack.accepted === false && ack.reason === "NOT_IMPLEMENTED",
      "autonomous mode is refused");

    ack = await command({ type: "safety.estop", args: {}, command_id: "e2e-5" });
    assert(ack.accepted === true, "emergency stop accepted");
    ack = await command({ type: "motion.backward", args: { speed: 30 }, command_id: "e2e-6" });
    assert(ack.accepted === false && ack.reason === "ESTOP_ACTIVE",
      "motion is blocked after E-stop");

    const audit = await fetch(base + "/api/eventlog?since=0", { headers: { Cookie: cookie } });
    const events = await audit.json();
    assert(events.events.length >= 4, "audit event log records the commands");

    const logout = await fetch(base + "/api/session/logout", {
      method: "POST",
      headers: authHeaders,
      body: "{}",
    });
    assert(logout.status === 200, "logout returns 200");
    const after = await fetch(base + "/api/state", { headers: { Cookie: cookie } });
    assert(after.status === 401, "session is invalid after logout");

    assert(!logs.includes("background integration error"),
      "background poll loop must not throw (alerts rely on it)");
    console.log("E2E_HTTP_SMOKE_OK: login, telemetry, safety rejection, E-stop, audit and logout");
  } catch (error) {
    console.error(logs);
    throw error;
  } finally {
    child.kill();
    await new Promise((resolve) => {
      const timer = setTimeout(() => {
        try { child.kill("SIGKILL"); } catch { /* already gone */ }
        resolve();
      }, 2000);
      child.once("exit", () => {
        clearTimeout(timer);
        resolve();
      });
    });
    for (let attempt = 0; attempt < 5; attempt += 1) {
      try {
        fs.rmSync(tempDir, { recursive: true, force: true });
        break;
      } catch {
        await new Promise((resolve) => setTimeout(resolve, 200));
      }
    }
  }
}

main().catch((error) => {
  console.error(String(error && error.message ? error.message : error));
  process.exit(1);
});
