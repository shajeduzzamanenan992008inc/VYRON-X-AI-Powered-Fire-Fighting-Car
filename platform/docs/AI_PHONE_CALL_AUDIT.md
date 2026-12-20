# VYRON-X AI — Phone Calling System Audit (Phase 3 status)

This document records the Phase 3 source audit. The changes are committed, but
repository HEAD is not evidence that they have been built or hardware-tested.

## Implemented or integrated in source

- Firmware `src/gsm/GsmModule`: non-blocking SIM800L driver, AT init, signal, registration, SMS send with cooldown, outgoing voice-call state machine via `ATD...;` (disabled by the firmware default), hangup `ATH`, call timeout, network-loss handling, retry/backoff.
- Firmware `CapabilityRegistry`: GSM optional hardware, never advertised as operational without hardware.
- Platform `protocol.py`: typed command allowlist, validation, acks.
- Platform `safety.py`: deterministic safety gate, pump interlocks, E-stop priority.
- Platform `device.py`: telemetry, SimulatedDevice, serial telemetry parser.
- Platform `hub.py`: command router, event log, SSE.
- Platform `server.py`: HTTP dashboard, cookie-session auth, SSE tickets and sim controls.
- Platform `console_link.py`: serial link to firmware console keys.
- Platform `telegram_bot.py`: long polling bot, chat allowlist.
- Platform tests: 207 tests pass in the Phase 3 environment. Firmware host
  tests could not be rerun because `g++` is unavailable.

## Implemented in software; external validation remains

- Firmware incoming call detection: `RING`, `+CLIP`, `+DTMF`, `CONNECT`; auto-answer and manual `answerCall()`/`rejectCall()`; ring timeout; DTMF storage. Audio path still not connected.
- Platform telephony manager: call states, incoming/outgoing, auth, timeouts, cooldown, dedup, escalation hooks.
- Platform caller auth: allowlist, roles, PIN, retries, lockout.
- Platform language registry: capability table for 11 languages; text-based detection; DTMF menu.
- Platform voice conversation service: context from telemetry, intent parsing, language switching, command routing through hub/safety gate.
- Platform emergency call engine: validation, dedup, escalation, fact-based templates.
- Dashboard: AI voice & telephony panel with status tiles and call controls.

## Missing from the phone-call path

- Real audio path between SIM800L and a voice gateway (codec, amplifier, echo cancellation).
- Voice gateway firmware (ESP32-S3 audio bridge).
- Real caller audio streaming over Internet.
- Barge-in / VAD / end-of-turn detection (needs audio).
- Outgoing call audio playback of emergency messages (needs audio).
- Outgoing dialing remains disabled by `ENABLE_EMERGENCY_CALL = false`; its
  host-test assertion must be run with the firmware compiler before changing
  this safety setting.

## Hardware and deployment required for phone audio

An actual voice path requires a compatible SIM800L microphone/speaker interface
or an external codec, microphone and speaker/amplifier with correct analog
levels, acoustic echo control, and a real-time audio transport/gateway if cloud
STT/TTS is desired. The current UART AT-command link carries control/status,
not call audio. The project has not validated any codec, gateway, latency,
carrier setup or speech path. AI phone conversation and automatic emergency
calls therefore remain disabled; do not infer them from successful call
control acknowledgements.

## Hardware-dependent

- SIM800L microphone/speaker wiring, audio codec, amplifier, level matching.
- GSM antenna, cellular voice service, SIM.
- ESP32-S3 resources for audio gateway.
- Physical E-stop, sensors, actuators.

## Cloud-dependent

- Live validation of the dashboard's OpenAI/Gemini text and transcription providers.
- Cloud incident records, Telegram already optional.

## Verification status

- Platform unit tests: 207 passed.
- Firmware host suite and board builds: not rerun in this environment because
  the required compiler/toolchain is unavailable.

## Not yet verified

- Any real phone call, audio quality, latency, barge-in.
- Modem firmware variants (AT command differences).
- Cloud provider APIs (no credentials were available for live calls).
- Dashboard telephony panel in a browser (server starts; not visually checked).

## Integration blockers

- No audio hardware or codec available in this environment.
- No cloud API keys; provider integrations could not be live-tested.
- Six board targets: only ESP32-S3/ESP32/GIGA have Wi-Fi; audio gateway feasibility per board documented in spec but not measured.


No SIM800L phone call, carrier/network registration, live WhatsApp/Telegram
credential, live AI API request or Supabase account was available for an
end-to-end hardware/service test. Spoken phone-call audio, microphone/speaker
streaming and physical camera input remain unverified; AI fire classification
and autonomous drive are not implemented. Software video recording and the
optional media upload worker exist, but no real camera/cloud media transfer was
validated.
