/* VYRON-X AI dashboard client.
 * Telemetry arrives over Server-Sent Events. Commands are POSTed and the
 * server's acknowledgement is shown as-is, never assumed.
 */
(function () {
  "use strict";

  var SESSION = "web-" + Math.random().toString(36).slice(2, 8);
  var state = {
    timeline: [], source: null, joystick: null, current: null,
    csrf: "", authenticated: false, streamTimer: null, streamGeneration: 0,
    voiceStatusTimer: null, actuationBusy: false, latestVisionEvent: null,
    role: "", permissions: [], pendingVoiceConfirm: ""
  };
  var el = function (id) { return document.getElementById(id); };

  /* ---------------- session ---------------- */
  function token() { return el("token").value.trim(); }

  function apiFetch(url, options) {
    var request = Object.assign({}, options || {});
    var headers = Object.assign({}, request.headers || {});
    request.headers = headers;
    request.credentials = "same-origin";
    var method = String(request.method || "GET").toUpperCase();
    if (method !== "GET" && url !== "/api/session") {
      if (state.csrf) headers["X-VYRON-CSRF"] = state.csrf;
    }
    return fetch(url, request);
  }

  function expireSession(message) {
    state.authenticated = false;
    state.csrf = "";
    state.streamGeneration += 1;
    if (state.source) state.source.close();
    state.source = null;
    if (state.streamTimer) clearTimeout(state.streamTimer);
    state.streamTimer = null;
    if (state.voiceStatusTimer) clearInterval(state.voiceStatusTimer);
    state.voiceStatusTimer = null;
    setConn(false);
    el("authMsg").textContent = message || "Session expired. Connect again.";
  }

  function applyRole(data) {
    var role = (data && data.role) || "observer";
    var permissions = (data && data.permissions) || [];
    state.role = role;
    state.permissions = permissions;
    var chip = el("roleChip");
    if (chip) {
      chip.textContent = "role: " + role;
      chip.classList.remove("hidden");
      chip.className = "chip " + (role === "observer" ? "warn" :
        (role === "admin" ? "ok" : ""));
    }
    var canGeneral = permissions.indexOf("command.general") >= 0;
    var canSafe = permissions.indexOf("command.safe") >= 0;
    document.querySelectorAll("[data-actuation]").forEach(function (button) {
      button.disabled = !canGeneral;
    });
    document.querySelectorAll("[data-cmd]").forEach(function (button) {
      var safe = button.dataset.cmd === "motion.stop" ||
        button.dataset.cmd === "pump.off";
      button.disabled = !(safe ? canSafe : canGeneral);
    });
    if (el("estopBtn")) el("estopBtn").disabled = !canSafe;
    if (el("joy")) {
      el("joy").setAttribute("aria-disabled", canGeneral ? "false" : "true");
      el("joy").tabIndex = canGeneral ? 0 : -1;
    }
    var cameraOn = permissions.indexOf("camera.control") >= 0;
    ["cameraAnalyze", "cameraRecordStart", "cameraRecordStop",
      "cameraTelegramPhoto"].forEach(function (id) {
      if (el(id)) el(id).disabled = !cameraOn;
    });
    if (permissions.indexOf("vision.confirm") < 0) {
      ["visionConfirmFire", "visionConfirmSmoke", "visionFalseAlarm",
        "visionNeedsInspection"].forEach(function (id) {
        if (el(id)) el(id).disabled = true;
      });
    }
    var settingsCard = el("settingsCard");
    if (settingsCard) settingsCard.classList.toggle(
      "hidden", permissions.indexOf("settings.read") < 0
    );
    var deleteButton = el("archiveDeleteOld");
    if (deleteButton && permissions.indexOf("archive.delete") < 0) {
      deleteButton.disabled = true;
    }
  }

  function startAuthenticated() {
    state.authenticated = true;
    apiFetch("/api/state")
      .then(function (response) {
        if (!response.ok) {
          if (response.status === 401) expireSession("Session expired. Connect again.");
          throw new Error("HTTP " + response.status);
        }
        return response.json();
      })
      .then(function (snap) {
        if (!state.authenticated) return;
        el("authMsg").textContent = "";
        render(snap);
        startStream();
        if (state.permissions.indexOf("settings.read") >= 0 &&
            typeof state.settingsRefresh === "function") state.settingsRefresh();
        if (typeof state.archiveRefresh === "function") state.archiveRefresh();
        if (typeof state.aiRefresh === "function") state.aiRefresh();
        if (typeof state.cameraRefresh === "function") state.cameraRefresh();
        if (typeof state.voiceStatusRefresh === "function") {
          state.voiceStatusRefresh();
          if (!state.voiceStatusTimer) {
            state.voiceStatusTimer = setInterval(state.voiceStatusRefresh, 5000);
          }
        }
        if (typeof state.commsRefresh === "function") state.commsRefresh();
      })
      .catch(function () { setConn(false); });
  }

  function connect() {
    var value = token();
    if (!value) {
      el("authMsg").textContent = "Enter the access token first.";
      return;
    }
    if (state.source) state.source.close();
    apiFetch("/api/session", {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-VYRON-Token": value },
      body: "{}"
    })
      .then(function (response) {
        return response.json().then(function (data) {
          if (!response.ok) throw new Error(data.error || ("HTTP " + response.status));
          return data;
        });
      })
      .then(function (data) {
        state.csrf = data.csrf_token;
        applyRole(data);
        el("token").value = "";
        startAuthenticated();
      })
      .catch(function (error) {
        el("authMsg").textContent = "Token refused or server unreachable.";
        setConn(false);
      });
  }

  function startStream() {
    if (!state.authenticated) return;
    var generation = ++state.streamGeneration;
    apiFetch("/api/events/ticket", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}"
    }).then(function (response) {
      return response.json().then(function (data) {
        if (!response.ok) {
          if (response.status === 401) expireSession("Session expired. Connect again.");
          throw new Error(data.error || ("HTTP " + response.status));
        }
        return data.ticket;
      });
    }).then(function (ticket) {
      if (!state.authenticated || generation !== state.streamGeneration) return;
      var source = new EventSource("/api/events?ticket=" + encodeURIComponent(ticket));
      state.source = source;
      source.onopen = function () { setConn(true); };
      source.onmessage = function (event) {
        setConn(true);
        try { render(JSON.parse(event.data)); } catch (error) { /* ignore one bad frame */ }
      };
      source.onerror = function () {
        source.close();
        if (state.source === source) state.source = null;
        setConn(false);
        if (state.authenticated) {
          state.streamTimer = setTimeout(startStream, 1000);
        }
      };
    }).catch(function () {
      if (state.authenticated && generation === state.streamGeneration) {
        state.streamTimer = setTimeout(startStream, 3000);
      }
    });
  }

  function disconnect() {
    if (!state.authenticated) {
      expireSession("Disconnected.");
      return;
    }
    apiFetch("/api/session/logout", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: "{}"
    }).finally(function () {
      expireSession("Disconnected.");
    });
  }

  function restoreSession() {
    apiFetch("/api/session")
      .then(function (response) { return response.ok ? response.json() : null; })
      .then(function (data) {
        if (!data || !data.csrf_token) return;
        state.csrf = data.csrf_token;
        applyRole(data);
        startAuthenticated();
      })
      .catch(function () {});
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
    var flameList = Array.isArray(t.flame) ? t.flame : [];
    var flameCount = flameList.filter(Boolean).length;
    var flameEl = el("tFlame");
    if (flameEl) {
      flameEl.textContent = flameCount ? "ALERT " + flameCount + "/" + flameList.length : "clear";
      flameEl.className = flameCount ? "bad" : "ok";
    }
    var gasEl = el("tGas");
    if (gasEl) {
      gasEl.textContent = t.gas ? "ALERT" : "clear";
      gasEl.className = t.gas ? "bad" : "ok";
    }
    var banner = el("alertBanner");
    if (banner) {
      var alerts = [];
      if (flameCount) alerts.push("Flame sensor warning: " + flameCount + " sensor(s) active — verify visually. Pump stays off unless safety rules allow it.");
      if (t.gas) alerts.push("Gas or smoke sensor warning — keep clear and inspect.");
      if (t.estop) alerts.push("Emergency stop latched" + (t.estop_input ? " (physical switch pressed)" : "") + ".");
      if (t.critical) alerts.push("Critical hardware fault: " + (t.fault_names.join(", ") || "unknown") + ".");
      if (alerts.length) {
        banner.textContent = alerts.join(" · ");
        banner.classList.remove("hidden");
      } else {
        banner.textContent = "";
        banner.classList.add("hidden");
      }
    }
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
    el("linkChip").textContent = "link: " + snap.device_link +
      (t.connected ? " · telemetry fresh" : " · telemetry stale/offline");
    el("linkChip").className = t.simulated ? "chip warn" :
      (t.connected ? "chip ok" : "chip bad");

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
    return apiFetch("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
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
    apiFetch("/api/deadman", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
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
  function lockActuation(lock) {
    Array.prototype.forEach.call(document.querySelectorAll("[data-actuation]"), function (button) {
      if (lock) {
        button.dataset.priorDisabled = button.disabled ? "1" : "";
        button.disabled = true;
      } else {
        button.disabled = button.dataset.priorDisabled === "1";
      }
    });
  }

  function lockedSend(button, type, args) {
    if (state.actuationBusy) return;
    state.actuationBusy = true;
    lockActuation(true);
    var original = button ? button.textContent : "";
    if (button) {
      button.setAttribute("aria-busy", "true");
      button.textContent = "Sending…";
    }
    Promise.resolve(send(type, args)).finally(function () {
      state.actuationBusy = false;
      lockActuation(false);
      if (button) {
        button.removeAttribute("aria-busy");
        button.textContent = original;
      }
    });
  }

  function setupButtons() {
    Array.prototype.forEach.call(document.querySelectorAll("[data-cmd]"), function (button) {
      button.addEventListener("click", function () {
        if (button.dataset.cmd === "motion.stop") { send("motion.stop", {}); return; }
        lockedSend(button, button.dataset.cmd, {});
      });
    });
    el("estopBtn").addEventListener("click", function () { send("safety.estop"); });
    el("resetBtn").addEventListener("click", function () {
      if (confirm("Reset clears latched faults. The physical E-stop must be released.")) {
        lockedSend(el("resetBtn"), "safety.reset", {});
      }
    });
    el("speed").addEventListener("input", function () {
      el("speedOut").textContent = el("speed").value + "%";
    });
    el("modeManual").addEventListener("click", function () {
      lockedSend(el("modeManual"), "mode.set", { mode: "manual" });
    });
    el("modeAssisted").addEventListener("click", function () {
      lockedSend(el("modeAssisted"), "mode.set", { mode: "assisted" });
    });
    el("nozzleAngle").addEventListener("input", function () {
      el("nozzleOut").textContent = el("nozzleAngle").value + "°";
    });
    el("nozzleSetBtn").addEventListener("click", function () {
      lockedSend(el("nozzleSetBtn"), "nozzle.set", { angle: parseInt(el("nozzleAngle").value, 10) });
    });
    el("connectBtn").addEventListener("click", connect);
    el("disconnectBtn").addEventListener("click", disconnect);
    el("token").addEventListener("keydown", function (event) {
      if (event.key === "Enter") connect();
    });
  }

  function setupVoice() {
    var callBtn = el("callBtn");
    var lastAssistantReply = "";
    var mediaRecorder = null;
    var microphoneStream = null;
    var audioChunks = [];
    if (!callBtn) return;
    callBtn.addEventListener("click", function () {
      var number = el("callNumber").value.trim();
      if (!number) { el("voiceMsg").textContent = "Enter a number first."; return; }
      apiFetch("/api/call", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ number: number, reason: "operator_request", severity: "warning" })
      }).then(function (r) { return r.json(); })
        .then(function (data) { el("voiceMsg").textContent = JSON.stringify(data); })
        .catch(function (e) { el("voiceMsg").textContent = "error: " + e.message; });
    });
    el("answerBtn").addEventListener("click", function () {
      apiFetch("/api/call/answer", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" })
        .then(function (r) { return r.json(); })
        .then(function (data) { el("voiceMsg").textContent = JSON.stringify(data); });
    });
    el("verifyPinBtn").addEventListener("click", function () {
      var pin = el("callPin").value;
      if (!pin) { el("voiceMsg").textContent = "Enter the caller PIN first."; return; }
      apiFetch("/api/call/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pin: pin })
      }).then(function (r) { return r.json(); })
        .then(function (data) {
          el("voiceMsg").textContent = JSON.stringify(data);
          el("callPin").value = "";
        })
        .catch(function (e) { el("voiceMsg").textContent = "error: " + e.message; });
    });
    el("hangupBtn").addEventListener("click", function () {
      apiFetch("/api/call/hangup", { method: "POST", headers: { "Content-Type": "application/json" }, body: "{}" })
        .then(function (r) { return r.json(); })
        .then(function (data) { el("voiceMsg").textContent = JSON.stringify(data); });
    });

    function showVoiceConfirmation(data) {
      var button = el("assistantConfirmBtn");
      if (data && data.confirmation_required && data.confirmation_token) {
        state.pendingVoiceConfirm = data.confirmation_token;
        if (button) button.classList.remove("hidden");
      } else {
        state.pendingVoiceConfirm = "";
        if (button) button.classList.add("hidden");
      }
    }

    function sendAssistantText() {
      var input = el("assistantText");
      var question = input.value.trim();
      if (!question) return;
      el("assistantReply").textContent = "Processing…";
      var payload = { text: question };
      if (state.pendingVoiceConfirm) {
        payload.confirmation_token = state.pendingVoiceConfirm;
      }
      apiFetch("/api/voice/text", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      }).then(function (response) {
        return response.json().then(function (data) {
          if (!response.ok) throw new Error(data.error || ("HTTP " + response.status));
          return data;
        });
      }).then(function (data) {
        el("assistantReply").textContent = data.reply || "No response";
        lastAssistantReply = data.reply || "";
        showVoiceConfirmation(data);
        if (data.command_result) {
          var ack = data.command_result;
          logLine(el("cmdLog"), !!ack.accepted, "text",
            ack.detail || ack.reason || (ack.accepted ? "accepted" : "rejected"));
        }
        if (!data.confirmation_required) input.value = "";
      }).catch(function (error) {
        el("assistantReply").textContent = "Assistant error: " + error.message;
      });
    }

    function confirmAssistantCommand() {
      if (!state.pendingVoiceConfirm) return;
      el("assistantReply").textContent = "Sending confirmed command…";
      apiFetch("/api/voice/confirm", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ confirmation_token: state.pendingVoiceConfirm })
      }).then(function (response) {
        return response.json().then(function (data) {
          if (!response.ok) throw new Error(data.error || ("HTTP " + response.status));
          return data;
        });
      }).then(function (data) {
        el("assistantReply").textContent = data.reply || "No response";
        lastAssistantReply = data.reply || "";
        if (data.command_result) {
          var ack = data.command_result;
          showCommandDecision(ack);
          logLine(el("cmdLog"), !!ack.accepted, "confirmed",
            ack.detail || ack.reason || (ack.accepted ? "accepted" : "rejected"));
        }
        state.pendingVoiceConfirm = "";
        el("assistantConfirmBtn").classList.add("hidden");
      }).catch(function (error) {
        el("assistantReply").textContent = "Confirmation failed: " + error.message;
      });
    }
    function stopMicrophoneTracks() {
      if (microphoneStream) {
        microphoneStream.getTracks().forEach(function (track) { track.stop(); });
        microphoneStream = null;
        el("browserMicStatus").textContent = "Inactive";
      }
    }

    function showCommandDecision(result) {
      if (!result) {
        el("commandAuthorizationStatus").textContent = "No control command issued";
        el("safetyRejectionStatus").textContent = "—";
        return;
      }
      el("commandAuthorizationStatus").textContent =
        result.accepted ? "Accepted by backend" : "Rejected by backend";
      el("safetyRejectionStatus").textContent = result.accepted
        ? "—"
        : (result.detail || result.reason || "Command rejected");
    }

    el("voiceRecordStart").addEventListener("click", async function () {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia ||
          !window.MediaRecorder) {
        el("voiceCaptureStatus").textContent =
          "This browser does not support microphone recording.";
        el("browserMicStatus").textContent = "Unsupported";
        el("voiceSessionStatus").textContent = "Unavailable";
        return;
      }
      try {
        microphoneStream = await navigator.mediaDevices.getUserMedia({audio:true});
        el("browserMicStatus").textContent = "Connected";
        var formats = [
          "audio/webm;codecs=opus", "audio/webm",
          "audio/ogg;codecs=opus", "audio/mp4"
        ];
        var chosen = formats.find(function (format) {
          return MediaRecorder.isTypeSupported(format);
        }) || "";
        mediaRecorder = chosen
          ? new MediaRecorder(microphoneStream, {mimeType:chosen})
          : new MediaRecorder(microphoneStream);
        audioChunks = [];
        mediaRecorder.ondataavailable = function (event) {
          if (event.data && event.data.size) audioChunks.push(event.data);
        };
        mediaRecorder.onerror = function (event) {
          el("voiceCaptureStatus").textContent =
            "Microphone recording error: " + (event.error ? event.error.message : "unknown error");
          el("voiceSessionStatus").textContent = "Error";
          el("safetyRejectionStatus").textContent =
            event.error ? event.error.message : "Microphone recording error";
          el("voiceRecordStart").disabled = false;
          el("voiceRecordStop").disabled = true;
          stopMicrophoneTracks();
        };
        mediaRecorder.onstop = function () {
          var blob = new Blob(audioChunks, {
            type: mediaRecorder.mimeType || "audio/webm"
          });
          stopMicrophoneTracks();
          if (!blob.size) {
            el("voiceCaptureStatus").textContent = "No audio was captured.";
            el("voiceSessionStatus").textContent = "Error";
            return;
          }
          if (blob.size > 20 * 1024 * 1024) {
            el("voiceCaptureStatus").textContent = "Audio exceeds the 20 MB limit.";
            el("voiceSessionStatus").textContent = "Error";
            return;
          }
          var mediaType = (blob.type || "audio/webm").split(";")[0];
          var requestStartedAt = performance.now();
          el("voiceSessionStatus").textContent = "Transcribing";
          el("voiceCaptureStatus").textContent =
            "Uploading audio for automatic speech-language detection…";
          apiFetch("/api/voice/transcribe", {
            method:"POST",
            headers:{
              "Content-Type":mediaType
            },
            body:blob
          }).then(function (response) {
            return response.json().then(function (data) {
              if (!response.ok) throw new Error(data.error || ("HTTP " + response.status));
              return data;
            });
          }).then(function (data) {
            el("assistantText").value = data.transcript || "";
            el("assistantReply").textContent = data.reply || "No response";
            lastAssistantReply = data.reply || "";
            showVoiceConfirmation(data);
            el("voiceSessionStatus").textContent = "Idle";
            el("detectedLanguageStatus").textContent =
              data.language || "Provider did not report";
            el("audioLatencyStatus").textContent =
              Math.round(performance.now() - requestStartedAt) + " ms (upload + STT)";
            el("voiceCaptureStatus").textContent =
              "Transcript: " + (data.transcript || "");
            if (data.command_result) {
              var result = data.command_result;
              showCommandDecision(result);
              logLine(el("cmdLog"), !!result.accepted, "voice",
                result.detail || result.reason || (result.accepted ? "accepted" : "rejected"));
            } else {
              showCommandDecision(null);
            }
            if (typeof state.voiceStatusRefresh === "function") {
              state.voiceStatusRefresh();
            }
          }).catch(function (error) {
            el("voiceCaptureStatus").textContent =
              "Speech-to-text failed: " + error.message;
            el("voiceSessionStatus").textContent = "Error";
            el("safetyRejectionStatus").textContent = error.message;
          });
        };
        mediaRecorder.start(500);
        el("voiceRecordStart").disabled = true;
        el("voiceRecordStop").disabled = false;
        el("voiceSessionStatus").textContent = "Listening";
        el("voiceCaptureStatus").textContent = "Recording microphone audio…";
      } catch (error) {
        el("voiceCaptureStatus").textContent =
          "Microphone unavailable: " + error.message;
        el("browserMicStatus").textContent = "Unavailable";
        el("voiceSessionStatus").textContent = "Error";
        el("safetyRejectionStatus").textContent = error.message;
        stopMicrophoneTracks();
      }
    });

    el("voiceRecordStop").addEventListener("click", function () {
      if (mediaRecorder && mediaRecorder.state !== "inactive") {
        el("voiceRecordStop").disabled = true;
        el("voiceRecordStart").disabled = false;
        el("voiceSessionStatus").textContent = "Transcribing";
        mediaRecorder.stop();
      }
    });

    el("voiceSpeakReply").addEventListener("click", function () {
      var reply = lastAssistantReply || el("assistantReply").textContent;
      if (!reply || !window.speechSynthesis || !window.SpeechSynthesisUtterance) {
        el("voiceCaptureStatus").textContent =
          "Browser text-to-speech is not available.";
        el("browserSpeakerStatus").textContent = "Unavailable";
        return;
      }
      window.speechSynthesis.cancel();
      var utterance = new SpeechSynthesisUtterance(reply);
      utterance.lang = navigator.language || "en-US";
      window.speechSynthesis.speak(utterance);
      el("browserSpeakerStatus").textContent =
        "Browser API available; physical output not verified";
    });

    el("assistantSendBtn").addEventListener("click", sendAssistantText);
    el("assistantConfirmBtn").addEventListener("click", confirmAssistantCommand);
    el("assistantText").addEventListener("keydown", function (event) {
      if (event.key === "Enter") sendAssistantText();
    });
    state.aiRefresh = function () {
      if (!state.authenticated) return;
      apiFetch("/api/ai/status")
        .then(function (response) { return response.ok ? response.json() : null; })
        .then(function (data) {
          if (!data) {
            el("aiProviderStatus").textContent = "Status unavailable";
            return;
          }
          if (!data.available) {
            el("aiProviderStatus").textContent = "Not configured";
            el("assistantReply").textContent =
              "Cloud AI is not configured. Set OPENAI_API_KEY or GOOGLE_AI_API_KEY in .env.";
            return;
          }
          var providerLabel = data.provider || "unknown";
          if (Array.isArray(data.fallback_providers) && data.fallback_providers.length) {
            providerLabel += "; fallback: " + data.fallback_providers.join(", ");
          }
          if (data.last_provider) providerLabel += "; last successful: " + data.last_provider;
          el("aiProviderStatus").textContent = providerLabel;
          el("assistantReply").textContent =
            "Cloud AI configured (" + providerLabel + ", text only).";
        }).catch(function () {
          el("aiProviderStatus").textContent = "Status unavailable";
        });
    };
    state.voiceStatusRefresh = function () {
      if (!state.authenticated) return;
      apiFetch("/api/voice/status")
        .then(function (response) {
          return response.ok ? response.json() : Promise.reject(new Error("HTTP " + response.status));
        })
        .then(function (data) {
          var audio = data.embedded_audio || {};
          el("embeddedMicStatus").textContent =
            "Mic: " + (audio.microphone || "unknown") +
            "; speaker: " + (audio.speaker || "unknown");
          el("audioCodecStatus").textContent =
            (audio.codec || "unknown") + "; wake word: " +
            (audio.wake_word || "unknown");
          el("speechRecognitionStatus").textContent =
            data.speech_to_text_configured ? "OpenAI STT configured" : "STT not configured";
          if (!data.voice_service_available) {
            el("speechRecognitionStatus").textContent = "Voice service unavailable";
          }
        })
        .catch(function () {
          el("speechRecognitionStatus").textContent = "Status unavailable";
        });
      apiFetch("/api/mcp/status")
        .then(function (response) {
          return response.ok ? response.json() : Promise.reject(new Error("HTTP " + response.status));
        })
        .then(function (data) {
          var activity = data.recent_activity || [];
          if (!activity.length) {
            el("mcpActivityStatus").textContent = "No recent tool activity";
            return;
          }
          var last = activity[activity.length - 1];
          el("mcpActivityStatus").textContent = last.tool + ": " + last.outcome;
          if (last.outcome === "rejected") {
            el("safetyRejectionStatus").textContent = last.detail || "Safety or policy rejection";
          }
        })
        .catch(function () {
          el("mcpActivityStatus").textContent = "Status unavailable";
        });
    };
    el("browserMicStatus").textContent =
      navigator.mediaDevices && navigator.mediaDevices.getUserMedia
        ? "Permission required"
        : "Unsupported";
    el("browserSpeakerStatus").textContent =
      window.speechSynthesis && window.SpeechSynthesisUtterance
        ? "Browser API available; physical output not verified"
        : "Unavailable";
    state.aiRefresh();
  }

  function pollTelephony() {
    if (!state.authenticated) return;
    apiFetch("/api/telephony")
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) {
        if (!data) return;
        el("vCallState").textContent = data.state || "IDLE";
        el("vDirection").textContent = data.direction || "—";
        el("vNumber").textContent = data.number || "—";
        el("vLanguage").textContent = data.language || "—";
        el("vAuth").textContent = data.auth_verified ? "yes" : "no";
        el("vBackend").textContent = data.backend_available ? "ready" : "not configured";
      })
      .catch(function () { /* retry */ });
  }

  function setupSim() {
    function apply(field, value) {
      return apiFetch("/api/sim", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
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
    if (!state.authenticated) return;
    apiFetch("/api/eventlog?since=" + lastEventSeq)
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

  /* ---------------- persistent archive ---------------- */
  function setupArchive() {
    if (!el("archiveRefresh")) return;
    function url(path, filters) {
      var params = new URLSearchParams(filters || {});
      var query = params.toString();
      return path + (query ? "?" + query : "");
    }
    function show(records) {
      var target = el("archiveLog");
      target.textContent = "";
      if (!records.length) {
        var empty = document.createElement("p");
        empty.className = "muted small";
        empty.textContent = "No matching records.";
        target.appendChild(empty);
        return;
      }
      records.forEach(function (record) {
        var line = document.createElement("div");
        line.className = "logline";
        var tag = document.createElement("span");
        tag.className = "tag";
        tag.textContent = record.record_type + " · " + new Date(record.recorded_at_ms).toLocaleString();
        var body = document.createElement("span");
        body.className = "body";
        body.textContent = JSON.stringify(record.payload);
        line.appendChild(tag);
        line.appendChild(body);
        target.appendChild(line);
      });
    }
    function refresh() {
      if (!state.authenticated) return;
      var filters = {
        q: el("archiveSearch").value.trim(),
        kind: el("archiveKind").value,
        limit: "100",
        offset: "0"
      };
      Object.keys(filters).forEach(function (key) {
        if (!filters[key]) delete filters[key];
      });
      apiFetch(url("/api/archive", filters)).then(function (response) {
        return response.json().then(function (data) {
          if (!response.ok) throw new Error(data.error || ("HTTP " + response.status));
          return data;
        });
      }).then(function (data) {
        show(data.records || []);
        el("archiveMessage").textContent = "Showing " + data.records.length + " of " + data.total + " records.";
      }).catch(function (error) {
        el("archiveMessage").textContent = "Archive search failed: " + error.message;
      });
      apiFetch(url("/api/archive/status")).then(function (response) {
        return response.ok ? response.json() : null;
      }).then(function (data) {
        if (!data) return;
        el("archiveTotal").textContent = data.total_records;
        el("archivePending").textContent = data.unsynced_records;
        el("archiveCloud").textContent = data.cloud_enabled ? "enabled" : "local only";
        el("archiveWorker").textContent = data.sync_worker_running ? "running" :
          (data.cloud_enabled ? "stopped" : "local sampler");
        var mediaSync = data.media_sync || {};
        el("archiveMediaSync").textContent = mediaSync.configured
          ? (mediaSync.uploaded_files + " uploaded · " + mediaSync.pending_files + " pending")
          : "not configured";
        if (mediaSync.last_error) el("archiveMessage").textContent = mediaSync.last_error;
        if (data.last_error) el("archiveMessage").textContent = data.last_error;
      }).catch(function () {});
    }
    el("archiveRefresh").addEventListener("click", refresh);
    state.archiveRefresh = refresh;
    el("archiveSearch").addEventListener("keydown", function (event) {
      if (event.key === "Enter") refresh();
    });
    el("archiveExport").addEventListener("click", function () {
      apiFetch(url("/api/archive/export", {kind: el("archiveKind").value}))
        .then(function (response) {
          if (!response.ok) throw new Error("HTTP " + response.status);
          return response.blob();
        }).then(function (blob) {
          var downloadUrl = URL.createObjectURL(blob);
          var link = document.createElement("a");
          link.href = downloadUrl;
          link.download = "vyron-archive.json";
          link.click();
          URL.revokeObjectURL(downloadUrl);
        }).catch(function (error) {
          el("archiveMessage").textContent = "Export failed: " + error.message;
        });
    });
    el("archiveDeleteOld").addEventListener("click", function () {
      var days = parseInt(el("archiveRetentionDays").value, 10);
      if (!Number.isFinite(days) || days < 1 || days > 3650) {
        el("archiveMessage").textContent = "Retention must be 1–3650 days.";
        return;
      }
      if (!confirm("Delete local and queued cloud records older than " + days + " days?")) return;
      apiFetch("/api/archive/delete", {
        method: "POST",
        headers: {"Content-Type":"application/json"},
        body: JSON.stringify({confirm:true,before_ms:Date.now()-days*86400000})
      }).then(function (response) {
        return response.json().then(function (data) {
          if (!response.ok) throw new Error(data.error || ("HTTP " + response.status));
          return data;
        });
      }).then(function (data) {
        el("archiveMessage").textContent = "Deleted " + data.deleted_local +
          " local records; cloud deletion will sync when available.";
        refresh();
      }).catch(function (error) {
        el("archiveMessage").textContent = "Delete failed: " + error.message;
      });
    });
    refresh();
  }

  /* ---------------- camera preview and recording ---------------- */
  function setupCamera() {
    if (!el("cameraRefresh")) return;
    var currentUrl = "";
    var cameraEnabled = false;
    function refresh() {
      if (!state.authenticated) return;
      apiFetch("/api/camera/status")
        .then(function (r) { return r.json(); })
        .then(function (data) {
          el("cameraStatus").textContent =
            "Camera: " + (data.configured ? (data.preview_running ? "streaming" : "configured") : "not configured") +
            " · FFmpeg: " + (data.ffmpeg_available ? "ready" : "missing") +
            " · Recording: " + (data.recording ? "ON" : "OFF");
          cameraEnabled = !!(data.configured && data.ffmpeg_available);
          if (!data.configured) el("cameraPlaceholder").textContent = "Camera not configured";
          else if (!data.ffmpeg_available) el("cameraPlaceholder").textContent = "FFmpeg not installed on server";
          if (data.last_error) el("cameraMessage").textContent = data.last_error;
          render(data.recordings || []);
          el("cameraRecordStart").disabled = !cameraEnabled || data.recording;
          el("cameraRecordStop").disabled = !data.recording;
        }).catch(function (e) { el("cameraMessage").textContent = e.message; });
    }
    state.cameraRefresh = refresh;
    function frame() {
      apiFetch("/api/camera/frame", {cache:"no-store"})
        .then(function (r) { if (!r.ok) throw new Error("No camera frame available yet"); return r.blob(); })
        .then(function (blob) {
          var next=URL.createObjectURL(blob), img=el("cameraFrame"), old=currentUrl;
          currentUrl=next; img.src=next; img.hidden=false;
          el("cameraPlaceholder").hidden=true;
          if (old) URL.revokeObjectURL(old);
        }).catch(function (e) { el("cameraMessage").textContent=e.message; });
    }
    function render(records) {
      var target=el("cameraRecordings"); target.textContent="";
      if (!records.length) {
        var empty=document.createElement("p"); empty.className="muted small";
        empty.textContent="No completed video recordings yet."; target.appendChild(empty); return;
      }
      records.forEach(function (record) {
        var row=document.createElement("div"); row.className="logline";
        var name=document.createElement("span"); name.className="tag"; name.textContent=record.name;
        var size=document.createElement("span"); size.className="body";
        size.textContent=(record.size_bytes/1048576).toFixed(2)+" MB";
        var link=document.createElement("a");
        link.textContent="Download";
        link.href="/api/camera/media?name="+encodeURIComponent(record.name);
        link.rel="noopener";
        var remove=document.createElement("button");
        remove.className="btn danger";
        remove.textContent="Delete";
        remove.addEventListener("click",function () {
          if (!confirm("Delete this video locally and from the cloud archive when synced?")) return;
          apiFetch("/api/camera/recording/delete",{
            method:"POST",
            headers:{"Content-Type":"application/json"},
            body:JSON.stringify({name:record.name})
          }).then(function(response){
            return response.json().then(function(data){
              if(!response.ok) throw new Error(data.error || ("HTTP "+response.status));
              return data;
            });
          }).then(function(){
            el("cameraMessage").textContent="Recording deleted.";
            refresh();
          }).catch(function(error){
            el("cameraMessage").textContent="Delete failed: "+error.message;
          });
        });
        row.appendChild(name); row.appendChild(size); row.appendChild(link);
        row.appendChild(remove); target.appendChild(row);
      });
    }
    function record(action) {
      apiFetch("/api/camera/record/"+action,{method:"POST",
        headers:{"Content-Type":"application/json"},body:"{}"})
        .then(function(r){return r.json().then(function(d){if(!r.ok)throw new Error(d.reason||d.error||("HTTP "+r.status));return d;});})
        .then(function(){el("cameraMessage").textContent=action==="start"?"Recording started.":"Recording stopped.";refresh();})
        .catch(function(e){el("cameraMessage").textContent="Recording error: "+e.message;});
    }
    el("cameraAnalyze").addEventListener("click",function () {
      el("cameraVisionResult").textContent="Analysing current camera frame…";
      apiFetch("/api/camera/analyze",{
        method:"POST",
        headers:{"Content-Type":"application/json"},
        body:"{}"
      }).then(function(response){
        return response.json().then(function(data){
          if(!response.ok) throw new Error(data.error || ("HTTP "+response.status));
          return data;
        });
      }).then(function(data){
        el("cameraVisionResult").textContent =
          "ADVISORY ONLY · No actuator action: " + data.observation;
        el("cameraMessage").textContent =
          "Human inspection required. The AI result does not confirm fire class.";
        refreshVisionHistory();
      }).catch(function(error){
        el("cameraVisionResult").textContent="Vision analysis unavailable: "+error.message;
      });
    });
    function renderVisionHistory(data) {
      var target = el("visionHistory");
      if (!target) return;
      var events = data.events || [];
      target.textContent = "";
      if (!events.length) {
        var empty = document.createElement("p");
        empty.className = "muted small";
        empty.textContent = "No advisory events yet. Run “AI visual advisory” to record one.";
        target.appendChild(empty);
      } else {
        events.slice().reverse().forEach(function (event) {
          var line = document.createElement("div");
          line.className = "logline";
          var tag = document.createElement("span");
          tag.className = "tag";
          tag.textContent = new Date(event.timestamp_ms).toLocaleTimeString() + " · " + event.state;
          var body = document.createElement("span");
          body.className = "body";
          body.textContent = "label " + event.label + " · confidence " +
            Number(event.confidence).toFixed(2) + " · " +
            (event.accepted ? event.reason || "advisory only" : event.reason) +
            " · actuator: " + event.actuator_action;
          line.appendChild(tag);
          line.appendChild(body);
          target.appendChild(line);
        });
      }
      var latest = null;
      for (var i = events.length - 1; i >= 0; i -= 1) {
        if (events[i].accepted && (events[i].label === "flame" || events[i].label === "smoke")) {
          latest = events[i];
          break;
        }
      }
      state.latestVisionEvent = latest;
      ["visionConfirmFire", "visionConfirmSmoke", "visionFalseAlarm", "visionNeedsInspection"].forEach(function (id) {
        var button = el(id);
        if (button) button.disabled = !latest;
      });
    }
    function refreshVisionHistory() {
      if (!state.authenticated) return;
      apiFetch("/api/vision/history?limit=10")
        .then(function (response) {
          if (!response.ok) throw new Error("HTTP " + response.status);
          return response.json();
        })
        .then(renderVisionHistory)
        .catch(function () { /* the next refresh retries */ });
    }
    function confirmVision(decision) {
      if (!state.latestVisionEvent) {
        el("visionConfirmMessage").textContent = "No advisory detection to confirm.";
        return;
      }
      el("visionConfirmMessage").textContent = "Recording operator observation…";
      apiFetch("/api/vision/confirm", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ decision: decision, frame_id: state.latestVisionEvent.frame_id })
      }).then(function (response) {
        return response.json().then(function (data) {
          if (!response.ok) throw new Error(data.error || ("HTTP " + response.status));
          return data;
        });
      }).then(function () {
        el("visionConfirmMessage").textContent =
          "Operator observation stored as an advisory record. No actuator command was sent.";
        refreshVisionHistory();
      }).catch(function (error) {
        el("visionConfirmMessage").textContent = "Confirmation failed: " + error.message;
      });
    }
    var visionDecisions = {
      visionConfirmFire: "fire_observed",
      visionConfirmSmoke: "smoke_observed",
      visionFalseAlarm: "false_alarm",
      visionNeedsInspection: "needs_inspection"
    };
    Object.keys(visionDecisions).forEach(function (id) {
      var button = el(id);
      if (button) button.addEventListener("click", function () { confirmVision(visionDecisions[id]); });
    });
    state.visionRefresh = refreshVisionHistory;
    el("cameraTelegramPhoto").addEventListener("click", function () {
      el("cameraMessage").textContent = "Queueing camera snapshot for Telegram…";
      apiFetch("/api/telegram/photo", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: "{}"
      }).then(function (response) {
        return response.json().then(function (data) {
          if (!response.ok) throw new Error(data.error || ("HTTP " + response.status));
          return data;
        });
      }).then(function (data) {
        el("cameraMessage").textContent = data.queued
          ? "Camera snapshot queued for allowlisted Telegram chats (advisory evidence only)."
          : "Snapshot was not queued.";
      }).catch(function (error) {
        el("cameraMessage").textContent = "Telegram snapshot unavailable: " + error.message;
      });
    });
    el("cameraRefresh").addEventListener("click",refresh);
    el("cameraRecordStart").addEventListener("click",function(){record("start");});
    el("cameraRecordStop").addEventListener("click",function(){record("stop");});
    refresh();
    refreshVisionHistory();
    setInterval(refresh,5000);
    setInterval(function () { if (cameraEnabled) frame(); },1000);
  }

  /* ---------------- communications & cloud status ---------------- */
  function setupComms() {
    if (!el("commTelegram")) return;
    function setText(id, text, cls) {
      var node = el(id);
      if (!node) return;
      node.textContent = text;
      if (cls !== undefined) node.className = cls;
    }
    function refresh() {
      if (!state.authenticated) return;
      apiFetch("/api/telegram/status")
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (data) {
          if (!data) { setText("commTelegram", "status unavailable", "bad"); return; }
          setText("commTelegram", data.configured ? "configured" : "not configured", data.configured ? "ok" : "");
          var notifier = data.notifier || {};
          setText("commTelegramWorker", data.configured
            ? (data.polling_running ? "polling" : "polling stopped") + " · " +
              (notifier.worker_running ? "sender ready" : "sender stopped") +
              " · sent " + (notifier.sent || 0) + " · failed " + (notifier.failed || 0)
            : "not running", data.configured && data.polling_running ? "ok" : "");
          if (data.error) el("commMessage").textContent = "Telegram error: " + data.error;
        })
        .catch(function () { setText("commTelegram", "status unavailable", "bad"); });
      apiFetch("/api/whatsapp/status")
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (data) {
          if (!data) { setText("commWhatsApp", "status unavailable", "bad"); return; }
          setText("commWhatsApp", data.configured
            ? (data.worker_running ? "configured · worker running" : "configured · worker stopped")
            : "not configured", data.configured ? "ok" : "");
          setText("commWhatsAppQueue", data.configured
            ? "queue " + (data.queue_depth || 0) + " · sent " + (data.sent || 0) +
              " · failed " + (data.failed || 0) + " · duplicates blocked " + (data.deduplicated || 0)
            : "not running");
          if (data.last_error) el("commMessage").textContent = "WhatsApp: " + data.last_error;
        })
        .catch(function () { setText("commWhatsApp", "status unavailable", "bad"); });
      apiFetch("/api/telephony")
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (data) {
          if (!data) return;
          setText("commSim", data.backend_available
            ? "backend ready · call " + (data.state || "IDLE") : "not configured",
            data.backend_available ? "ok" : "");
        })
        .catch(function () { /* next poll retries */ });
      apiFetch("/api/archive/status")
        .then(function (r) { return r.ok ? r.json() : null; })
        .then(function (data) {
          if (!data) return;
          setText("commCloud", data.cloud_enabled
            ? "cloud enabled · worker " + (data.sync_worker_running ? "running" : "stopped")
            : "local only · cloud not configured",
            data.cloud_enabled && data.sync_worker_running ? "ok" : "");
          if (data.last_error) el("commMessage").textContent = "Sync: " + data.last_error;
        })
        .catch(function () { /* next poll retries */ });
    }
    state.commsRefresh = refresh;
    refresh();
  }

  /* ---------------- secure integration settings ---------------- */
  function setupSettings() {
    if (!el("settingsSaveBtn")) return;
    var ids = {
      VYRON_AI_PROVIDER:"settingAiProvider",
      VYRON_AI_MODEL:"settingAiModel",
      VYRON_STT_MODEL:"settingSttModel",
      VYRON_DEVICE_WIFI_SSID:"settingDeviceWifiSsid",
      VYRON_DEVICE_WIFI_PASSWORD:"settingDeviceWifiPassword",
      OPENAI_API_KEY:"settingOpenAiKey",
      GOOGLE_AI_API_KEY:"settingGeminiKey",
      VYRON_TELEGRAM_TOKEN:"settingTelegramToken",
      VYRON_TELEGRAM_CHAT_IDS:"settingTelegramChats",
      WHATSAPP_ACCESS_TOKEN:"settingWhatsAppToken",
      WHATSAPP_PHONE_NUMBER_ID:"settingWhatsAppPhoneId",
      WHATSAPP_VERIFY_TOKEN:"settingWhatsAppVerify",
      WHATSAPP_APP_SECRET:"settingWhatsAppSecret",
      WHATSAPP_ALLOWED_NUMBERS:"settingWhatsAppAllowed",
      WHATSAPP_API_VERSION:"settingWhatsAppVersion",
      VYRON_CALLER_ALLOWLIST:"settingCallerAllowlist",
      VYRON_CALLER_ROLE:"settingCallerRole",
      VYRON_CALLER_LANGUAGE:"settingCallerLanguage",
      VYRON_CALLER_PIN:"settingCallerPin",
      VYRON_EMERGENCY_CONTACTS:"settingEmergencyContacts",
      VYRON_CAMERA_URL:"settingCameraUrl",
      VYRON_FFMPEG_PATH:"settingFfmpeg",
      VYRON_MEDIA_DIR:"settingMediaDir",
      VYRON_VIDEO_SEGMENT_SECONDS:"settingVideoSegment",
      SUPABASE_URL:"settingSupabaseUrl",
      SUPABASE_SECRET_KEY:"settingSupabaseKey",
      VYRON_SUPABASE_TABLE:"settingSupabaseTable",
      VYRON_SUPABASE_MEDIA_BUCKET:"settingSupabaseMediaBucket"
    };
    var secretKeys = new Set([
      "OPENAI_API_KEY","GOOGLE_AI_API_KEY","VYRON_TELEGRAM_TOKEN",
      "WHATSAPP_ACCESS_TOKEN","WHATSAPP_VERIFY_TOKEN","WHATSAPP_APP_SECRET",
      "VYRON_CALLER_PIN","VYRON_CAMERA_URL","SUPABASE_SECRET_KEY",
      "VYRON_DEVICE_WIFI_PASSWORD"
    ]);
    var statusLabels = [
      ["OPENAI_API_KEY","OpenAI"],
      ["GOOGLE_AI_API_KEY","Gemini"],
      ["VYRON_TELEGRAM_TOKEN","Telegram"],
      ["WHATSAPP_ACCESS_TOKEN","WhatsApp"],
      ["SUPABASE_SECRET_KEY","Supabase"],
      ["VYRON_DEVICE_WIFI_SSID","Device Wi-Fi"],
      ["VYRON_SUPABASE_MEDIA_BUCKET","Media bucket"],
      ["VYRON_CAMERA_URL","Camera"],
      ["VYRON_CALLER_ALLOWLIST","Caller allowlist"]
    ];

    function renderStatus(flags) {
      var target = el("settingsConfigured");
      target.textContent = "";
      statusLabels.forEach(function (entry) {
        var tile = document.createElement("div");
        tile.className = "tile";
        var label = document.createElement("span");
        label.textContent = entry[1];
        var value = document.createElement("strong");
        value.textContent = flags[entry[0]] ? "configured" : "not configured";
        tile.appendChild(label);
        tile.appendChild(value);
        target.appendChild(tile);
      });
    }

    function refresh() {
      if (!state.authenticated) return;
      apiFetch("/api/settings")
        .then(function (response) {
          return response.json().then(function (data) {
            if (!response.ok) throw new Error(data.error || ("HTTP " + response.status));
            return data;
          });
        })
        .then(function (data) {
          renderStatus(data.configured || {});
          var values = data.values || {};
          Object.keys(ids).forEach(function (key) {
            if (secretKeys.has(key) || values[key] === undefined || values[key] === "") return;
            var input = el(ids[key]);
            if (!input) return;
            if (input.type === "checkbox") {
              input.checked = ["true","1","yes"].includes(String(values[key]).toLowerCase());
            } else {
              input.value = values[key];
            }
          });
          el("settingsStatus").textContent = data.restart_required
            ? "Saved · restart required" : "Secrets remain hidden";
          el("settingsMessage").textContent =
            "Configured flags only are returned. Enter a new secret to replace it; leave blank to keep the current value.";
        })
        .catch(function (error) {
          el("settingsStatus").textContent = "Settings unavailable";
          el("settingsMessage").textContent = error.message;
        });
    }

    el("settingsSaveBtn").addEventListener("click", function () {
      var updates = {};
      Object.keys(ids).forEach(function (key) {
        var input = el(ids[key]);
        if (!input) return;
        if (secretKeys.has(key) && !input.value) return;
        if (input.type === "checkbox") updates[key] = input.checked;
        else if (input.value !== "") updates[key] = input.value;
      });
      updates.VYRON_ENABLE_EMERGENCY_CALLS = el("settingEmergencyCalls").checked;
      el("settingsStatus").textContent = "Saving…";
      apiFetch("/api/settings", {
        method: "POST",
        headers: {"Content-Type":"application/json"},
        body: JSON.stringify(updates)
      }).then(function (response) {
        return response.json().then(function (data) {
          if (!response.ok) throw new Error(data.error || ("HTTP " + response.status));
          return data;
        });
      }).then(function (data) {
        secretKeys.forEach(function (key) { el(ids[key]).value = ""; });
        el("settingsStatus").textContent = "Saved · restart required";
        var wifiResult = data.device_wifi || "not_configured";
        el("settingsMessage").textContent =
          "Settings saved securely. Device Wi-Fi: " + wifiResult +
          ". Restart the dashboard process to reconnect integrations.";
        refresh();
      }).catch(function (error) {
        el("settingsStatus").textContent = "Save failed";
        el("settingsMessage").textContent = error.message;
      });
    });
    el("settingsRefreshBtn").addEventListener("click", refresh);
    state.settingsRefresh = refresh;
    refresh();
  }

  function boot() {
    setupButtons();
    setupJoystick();
    setupSim();
    setupVoice();
    setupArchive();
    setupCamera();
    setupComms();
    setupSettings();
    setInterval(pollEvents, 1500);
    setInterval(pollTelephony, 2000);
    setInterval(function () {
      if (state.authenticated && typeof state.commsRefresh === "function") state.commsRefresh();
    }, 5000);
    el("speedOut").textContent = el("speed").value + "%";
    restoreSession();
  }

  document.addEventListener("DOMContentLoaded", boot);
})();
