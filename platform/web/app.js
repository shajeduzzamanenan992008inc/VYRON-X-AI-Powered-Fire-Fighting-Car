/* VYRON-X AI dashboard client.
 * Telemetry arrives over Server-Sent Events. Commands are POSTed and the
 * server's acknowledgement is shown as-is, never assumed.
 */
(function () {
  "use strict";

  var SESSION = "web-" + Math.random().toString(36).slice(2, 8);
  var state = { timeline: [], source: null, joystick: null, current: null };
  var el = function (id) { return document.getElementById(id); };

  /* ---------------- token ---------------- */
  function token() { return el("token").value.trim(); }

  function connect() {
    var value = token();
    if (!value) {
      el("authMsg").textContent = "Enter the access token first.";
      return;
    }
    localStorage.setItem("vyronToken", value);
    if (state.source) state.source.close();
    fetch("/api/state?token=" + encodeURIComponent(value))
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (snap) {
        el("authMsg").textContent = "";
        render(snap);
        startStream(value);
      })
      .catch(function () {
        el("authMsg").textContent = "Token refused or server unreachable.";
        setConn(false);
      });
  }

  function startStream(value) {
    var source = new EventSource("/api/events?token=" + encodeURIComponent(value));
    state.source = source;
    source.onmessage = function (event) {
      setConn(true);
      try { render(JSON.parse(event.data)); } catch (error) { /* ignore one bad frame */ }
    };
    source.onerror = function () { setConn(false); };
  }

  function setConn(online) {
    var chip = el("connChip");
    chip.textContent = online ? "online" : "offline";
    chip.className = "chip " + (online ? "ok" : "bad");
  }

  /* ---------------- rendering ---------------- */
  function render(snap) {
    var t = snap.telemetry;
    el("tState").textContent = t.state;
    el("tMode").textContent = t.mode;
    var safety = el("tSafety");
    if (t.estop) { safety.textContent = "E-STOP"; safety.className = "bad"; }
    else if (t.critical) { safety.textContent = "FAULT"; safety.className = "bad"; }
    else { safety.textContent = "clear"; safety.className = "ok"; }
    el("tMotor").textContent = t.motor + " " + t.speed_pct + "%";
    el("tBattery").textContent = t.battery_valid ? t.battery_v.toFixed(2) + " V" : "n/a";
    el("tPump").textContent = t.pump ? "ON" : "off";
    el("tPump").className = t.pump ? "ok" : "";
    el("tServo").textContent = t.servo_angle + "°";
    el("tDist").textContent = t.distance_valid ? t.distance_cm + " cm" : "n/a";
    el("tTemp").textContent = t.temperature_c.toFixed(1) + " °C";
    el("tUptime").textContent = (t.uptime_ms / 1000).toFixed(1) + " s";
    el("firmwareLine").textContent = "firmware: " + t.firmware +
      "  ·  faults: " + (t.fault_names.join(", ") || "none");

    el("simChip").classList.toggle("hidden", !t.simulated);
    el("simCard").classList.toggle("hidden", !t.simulated);
    if (t.simulated) {
      el("simEstop").checked = !!t.estop_input;
      el("simFireClass").value = t.fire_class;
      el("simTankLow").checked = !!t.tank_low;
    }
    el("linkChip").textContent = "link: " + snap.device_link;
    if (t.simulated) el("linkChip").className = "chip warn";

  }

  function clearPlaceholder(target) {
    var first = target.firstElementChild;
    if (first && first.classList.contains("muted")) target.removeChild(first);
  }

  function logLine(target, ok, label, body) {
    clearPlaceholder(target);
    var line = document.createElement("div");
    line.className = "logline " + (ok ? "ok" : "bad");
    var tag = document.createElement("span");
    tag.className = "tag";
    tag.textContent = label;
    var text = document.createElement("span");
    text.className = "body";
    text.textContent = body;
    line.appendChild(tag);
    line.appendChild(text);
    target.insertBefore(line, target.firstChild);
    while (target.children.length > 60) target.removeChild(target.lastChild);
  }

  /* ---------------- commands ---------------- */
  function send(type, args) {
    var payload = { type: type, args: args || {}, source: SESSION };
    return fetch("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-VYRON-Token": token() },
      body: JSON.stringify(payload)
    })
      .then(function (r) { return r.json(); })
      .then(function (ack) {
        var stamp = new Date().toLocaleTimeString();
        logLine(el("cmdLog"), ack.accepted, stamp,
          type + " → " + (ack.accepted ? "ACCEPTED" : "REJECTED " + (ack.reason || "")) +
          (ack.detail ? " · " + ack.detail : "") + " · state " + ack.state);
        return ack;
      })
      .catch(function (error) {
        logLine(el("cmdLog"), false, new Date().toLocaleTimeString(),
          type + " → transport error: " + error.message);
      });
  }

  function deadman() {
    fetch("/api/deadman", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-VYRON-Token": token() },
      body: JSON.stringify({ source: SESSION })
    }).catch(function () { /* the device hold timeout is the fallback */ });
  }

  /* ---------------- joystick ---------------- */
  function setupJoystick() {
    var area = el("joy");
    var knob = el("knob");
    var radius = 74;
    var timer = null;

    function direction(dx, dy) {
      var limit = 14;
      if (Math.abs(dx) < limit && Math.abs(dy) < limit) return "motion.stop";
      if (Math.abs(dx) > Math.abs(dy)) return dx > 0 ? "motion.right" : "motion.left";
      return dy > 0 ? "motion.backward" : "motion.forward";
    }

    function speed() { return parseInt(el("speed").value, 10); }

    function emit(type) {
      if (state.current === type && type !== "motion.stop") return;
      state.current = type;
      send(type, type === "motion.stop" ? {} : { speed: speed() });
    }

    function move(event) {
      var box = area.getBoundingClientRect();
      var dx = event.clientX - (box.left + box.width / 2);
      var dy = event.clientY - (box.top + box.height / 2);
      var length = Math.hypot(dx, dy) || 1;
      var scale = Math.min(1, radius / length);
      knob.style.transform = "translate(" + (dx * scale) + "px," + (dy * scale) + "px)";
      emit(direction(dx, dy));
      if (Math.abs(dx) < 14 && Math.abs(dy) < 14 && timer) {
        clearInterval(timer); timer = null;
      }
      if (!timer && event.buttons > 0) {
        timer = setInterval(function () {
          if (state.current) send(state.current, { speed: speed() });
        }, 280);
      }
    }

    function release() {
      if (timer) { clearInterval(timer); timer = null; }
      knob.style.transform = "";
      state.current = "motion.stop";
      send("motion.stop");
      deadman();
    }

    area.addEventListener("pointerdown", function (event) {
      area.setPointerCapture(event.pointerId);
      move(event);
    });
    area.addEventListener("pointermove", function (event) {
      if (event.buttons > 0) move(event);
    });
    area.addEventListener("pointerup", release);
    area.addEventListener("pointercancel", release);
    area.addEventListener("lostpointercapture", release);

    document.addEventListener("visibilitychange", function () {
      if (document.hidden) release();
    });
    window.addEventListener("blur", function () { release(); });
  }

  /* ---------------- wiring ---------------- */
  function setupButtons() {
    Array.prototype.forEach.call(document.querySelectorAll("[data-cmd]"), function (button) {
      button.addEventListener("click", function () { send(button.dataset.cmd, {}); });
    });
    el("estopBtn").addEventListener("click", function () { send("safety.estop"); });
    el("resetBtn").addEventListener("click", function () {
      if (confirm("Reset clears latched faults. The physical E-stop must be released.")) {
        send("safety.reset");
      }
    });
    el("speed").addEventListener("input", function () {
      el("speedOut").textContent = el("speed").value + "%";
    });
    el("connectBtn").addEventListener("click", connect);
    el("token").addEventListener("keydown", function (event) {
      if (event.key === "Enter") connect();
    });
  }

  function setupVoice() {
    var callBtn = el("callBtn");
    if (!callBtn) return;
    callBtn.addEventListener("click", function () {
      var number = el("callNumber").value.trim();
      if (!number) { el("voiceMsg").textContent = "Enter a number first."; return; }
      fetch("/api/call", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-VYRON-Token": token() },
        body: JSON.stringify({ number: number, reason: "operator_request", severity: "warning" })
      }).then(function (r) { return r.json(); })
        .then(function (data) { el("voiceMsg").textContent = JSON.stringify(data); })
        .catch(function (e) { el("voiceMsg").textContent = "error: " + e.message; });
    });
    el("answerBtn").addEventListener("click", function () {
      fetch("/api/call/answer", { method: "POST", headers: { "X-VYRON-Token": token() }, body: "{}" })
        .then(function (r) { return r.json(); })
        .then(function (data) { el("voiceMsg").textContent = JSON.stringify(data); });
    });
    el("hangupBtn").addEventListener("click", function () {
      fetch("/api/call/hangup", { method: "POST", headers: { "X-VYRON-Token": token() }, body: "{}" })
        .then(function (r) { return r.json(); })
        .then(function (data) { el("voiceMsg").textContent = JSON.stringify(data); });
    });
  }

  function pollTelephony() {
    if (!token()) return;
    fetch("/api/telephony?token=" + encodeURIComponent(token()))
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        if (!data) return;
        el("vCallState").textContent = data.state || "IDLE";
        el("vDirection").textContent = data.direction || "—";
        el("vNumber").textContent = data.number || "—";
        el("vLanguage").textContent = data.language || "—";
        el("vAuth").textContent = data.auth_verified ? "yes" : "no";
      })
      .catch(function () { /* retry */ });
  }

  function setupSim() {
    function apply(field, value) {
      return fetch("/api/sim", {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-VYRON-Token": token() },
        body: JSON.stringify({ field: field, value: value })
      }).then(function (r) { return r.json(); })
        .then(function (result) {
          if (result.error) logLine(el("eventLog"), false, "sim", field + " refused: " + result.detail);
        });
    }
    el("simEstop").addEventListener("change", function (e) { apply("estop", e.target.checked); });
    el("simFireClass").addEventListener("change", function (e) { apply("fire_class", e.target.value); });
    el("simTankLow").addEventListener("change", function (e) { apply("tank_low", e.target.checked); });
    el("simBattery").addEventListener("change", function (e) {
      apply("battery_v", parseFloat(e.target.value) || 12.4);
    });
  }

  /* ---------------- events panel ---------------- */
  var lastEventSeq = 0;

  function pollEvents() {
    if (!token()) return;
    fetch("/api/eventlog?token=" + encodeURIComponent(token()) + "&since=" + lastEventSeq)
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        if (!data) return;
        lastEventSeq = data.last_seq;
        data.events.forEach(function (event) {
          logLine(el("eventLog"), event.accepted, "#" + event.seq, event.kind + " · " + event.detail);
        });
      })
      .catch(function () { /* the next poll retries */ });
  }

  function boot() {
    var saved = localStorage.getItem("vyronToken");
    if (saved) { el("token").value = saved; connect(); }
    setupButtons();
    setupJoystick();
    setupSim();
    setupVoice();
    setInterval(pollEvents, 1500);
    setInterval(pollTelephony, 2000);
    el("speedOut").textContent = el("speed").value + "%";
  }

  document.addEventListener("DOMContentLoaded", boot);
})();
