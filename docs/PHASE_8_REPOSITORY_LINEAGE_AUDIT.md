# Phase 8 Repository Lineage Audit

## Result

Remote `main` remains authoritative and still has no common ancestor with
Phase 7. During Phase 8, `main` advanced normally from the parentless root
`0d4e413…` to license commit `6089c50…`. That commit adds the project license
and README terms, without changing firmware/platform source. The change was
fetched and reviewed; Phase 8 was rebased locally onto the new tip and the
upstream license content was preserved. A non-force-pushed
`recovery/phase7-6e1b311` branch preserves the exact Phase 7 commit. Local and
remote `main` were not changed by Phase 8 work.

The original SHA-1 checkout and the backup recorded by the Phase 7 report are
not present in this environment. Their contents cannot be independently
compared or re-verified here. Consequently, this audit does not claim that all
original-checkout-only work has been recovered.

## Verified references

| Source | Commit | Parent(s) | Tree | Status |
|---|---|---|---|---|
| Current remote `main` | `6089c50ec87c5eb03974defa2c19ecc120c704aa730fbc7698b88e5691afdf5d` | `0d4e41367400284e1d5325a3289f1ccd37b456647b3eb76504bb077bb12462cb` | `e4ab099a40ad3f64a8cefda918ce64a17bd871b768c7313c3e164e7bbdb62a18` | Fetched and confirmed by `git ls-remote`; SHA-256 repository |
| Initial remote `main` root | `0d4e41367400284e1d5325a3289f1ccd37b456647b3eb76504bb077bb12462cb` | None | `97f0ee23dbcf3c6138e63a50fb6f93672e77ab822ac64b007cb5beab419076d6` | Historical root; parentless and still has no common ancestor with Phase 7 |
| Phase 7 commit | `6e1b311913b96f7d84f61254548629b6cb7994262948b51171b2d49d8590a9fb` | `f8002dcb384724ff4ee4ad3c3f6f486ee76c991d7c53ad92683ee79bf7837cdf` | `5a05894fe0efeaacc0a51967c9117e59ab9333ff371445718e6cc36e03b21ff6` | Fetchable; preserved at remote `recovery/phase7-6e1b311` |
| Phase 5 branch head | `e1c14897d4d524367bdb56739a0dc071bf1543ae0feb800b95078afabf09a392` | `8418b3a9281ae37e144d4297df826f40a273f656eaa30406f79b0c6915b8b115` | `250b49e5b219c2aacbfe091b25bd9cf6c328e4815d1eab726e20dff0735a61f9` | Still available at `shajeduzzamanenan992008inc-vyron-x-phase-5` |
| Original SHA-1 checkout (historical Phase 7 report) | `25caceba69abc009be1a89b2a8c5c382b8fad236` | Not re-verified | SHA-1 tree unavailable | Checkout and backup path are absent |
| Recovery clone checkout | `f8002dcb384724ff4ee4ad3c3f6f486ee76c991d7c53ad92683ee79bf7837cdf` | Available in clone | Available | Separate SHA-256 clone at `C:\Users\Enan\.copilot\session-state\5f8b2d5d-d03d-44bb-ba46-fdd7ff4df892\files\vyron-fresh-sha256`; old recovery refs fetched |

The Phase 7 report in the tree records the original backup path as
`D:\FTP\VYRON-X-AI-Powered-Fire-Fighting-Car.original-sha1-backup-20261220`
and states it was verified at that time. A current filesystem check and
inspection of the project/recovery locations found no such directory. This is
an availability limitation, not evidence that the backup was deleted by this
task. No recovery artifacts were deleted.

Remote refs were enumerated after creating the recovery branch: `main`,
`recovery/phase7-6e1b311`, and
`shajeduzzamanenan992008inc-vyron-x-phase-5`; no tags were present. The Phase 5
and Phase 7 histories share ancestor `f8002dcb…`. The original `main` root
`0d4e413…` has no parents; GitHub comparison reported no common ancestor
between that history and Phase 7. It was committed at
`2026-12-20T19:48:54+06:00`, about eight minutes after the Phase 7 commit at
`2026-12-20T19:40:23+06:00`. The current `6089c50…` is a normal child of that
root, not a restored Phase 7 descendant. This supports a historical
re-rooting/replacement, but does not establish who performed it or why.

## File-level comparison

### Phase 7 versus initial remote `main` root

The Phase 7 tree and initial `main` root contain the same 136 paths. Every path has the same blob object ID
and identical file contents. There are no additions, deletions, content
modifications, or content conflicts. There is one mode-only change:

| Path | Phase 7 | Current `main` | Classification |
|---|---|---|---|
| `platform/run_tests.sh` | `100755` | `100644` | Identical content; executable bit differs |

The CI workflow invokes this script using `bash ./run_tests.sh`, so the mode
difference does not prevent that workflow invocation. It remains recorded as a
metadata difference rather than silently normalized.

The complete 136-path inventory compared with identical blob contents is:

```text
.env.example
.github/workflows/ci.yml
.gitignore
README.md
VYRON_X_Fire_Fighting_Car/VYRON_X_Fire_Fighting_Car.ino
VYRON_X_Fire_Fighting_Car/docs/AI_VOICE_AUDIO_WIRING.md
VYRON_X_Fire_Fighting_Car/docs/ARCHITECTURE.md
VYRON_X_Fire_Fighting_Car/docs/ARDUINO_COMPATIBILITY.md
VYRON_X_Fire_Fighting_Car/docs/BOARD_COMPATIBILITY.md
VYRON_X_Fire_Fighting_Car/docs/BOARD_SETUP.md
VYRON_X_Fire_Fighting_Car/docs/BUILD_GUIDE.md
VYRON_X_Fire_Fighting_Car/docs/BUILD_REPORT.md
VYRON_X_Fire_Fighting_Car/docs/COMPONENTS.md
VYRON_X_Fire_Fighting_Car/docs/ESP32_S3_SETUP.md
VYRON_X_Fire_Fighting_Car/docs/FEATURE_MATRIX.md
VYRON_X_Fire_Fighting_Car/docs/FIRMWARE_SETUP.md
VYRON_X_Fire_Fighting_Car/docs/HARDWARE.md
VYRON_X_Fire_Fighting_Car/docs/HARDWARE_REQUIREMENTS.md
VYRON_X_Fire_Fighting_Car/docs/PIN_MAPPING.md
VYRON_X_Fire_Fighting_Car/docs/ROADMAP.md
VYRON_X_Fire_Fighting_Car/docs/SAFETY.md
VYRON_X_Fire_Fighting_Car/docs/TESTING.md
VYRON_X_Fire_Fighting_Car/docs/TROUBLESHOOTING.md
VYRON_X_Fire_Fighting_Car/docs/UNIVERSAL_ARCHITECTURE.md
VYRON_X_Fire_Fighting_Car/docs/WIRING_GUIDE.md
VYRON_X_Fire_Fighting_Car/src/boards/ArduinoGIGA/BoardAdapter.h
VYRON_X_Fire_Fighting_Car/src/boards/ArduinoMega/BoardAdapter.h
VYRON_X_Fire_Fighting_Car/src/boards/ArduinoNano/BoardAdapter.h
VYRON_X_Fire_Fighting_Car/src/boards/ArduinoUNO/BoardAdapter.h
VYRON_X_Fire_Fighting_Car/src/boards/CapabilityRegistry.cpp
VYRON_X_Fire_Fighting_Car/src/boards/CapabilityRegistry.h
VYRON_X_Fire_Fighting_Car/src/boards/ESP32/BoardAdapter.h
VYRON_X_Fire_Fighting_Car/src/boards/ESP32S3/BoardAdapter.h
VYRON_X_Fire_Fighting_Car/src/config/BoardConfig.h
VYRON_X_Fire_Fighting_Car/src/config/FeatureConfig.h
VYRON_X_Fire_Fighting_Car/src/config/PinConfig.h
VYRON_X_Fire_Fighting_Car/src/connectivity/WifiDashboard.cpp
VYRON_X_Fire_Fighting_Car/src/connectivity/WifiDashboard.h
VYRON_X_Fire_Fighting_Car/src/core/CommandGate.cpp
VYRON_X_Fire_Fighting_Car/src/core/CommandGate.h
VYRON_X_Fire_Fighting_Car/src/core/EventLog.cpp
VYRON_X_Fire_Fighting_Car/src/core/EventLog.h
VYRON_X_Fire_Fighting_Car/src/core/StateMachine.cpp
VYRON_X_Fire_Fighting_Car/src/core/StateMachine.h
VYRON_X_Fire_Fighting_Car/src/core/Text.h
VYRON_X_Fire_Fighting_Car/src/core/Types.h
VYRON_X_Fire_Fighting_Car/src/core/Watchdog.cpp
VYRON_X_Fire_Fighting_Car/src/core/Watchdog.h
VYRON_X_Fire_Fighting_Car/src/diagnostics/Diagnostics.cpp
VYRON_X_Fire_Fighting_Car/src/diagnostics/Diagnostics.h
VYRON_X_Fire_Fighting_Car/src/fire_system/SuppressionController.cpp
VYRON_X_Fire_Fighting_Car/src/fire_system/SuppressionController.h
VYRON_X_Fire_Fighting_Car/src/gsm/GsmModule.cpp
VYRON_X_Fire_Fighting_Car/src/gsm/GsmModule.h
VYRON_X_Fire_Fighting_Car/src/hal/AnalogInterface.cpp
VYRON_X_Fire_Fighting_Car/src/hal/AnalogInterface.h
VYRON_X_Fire_Fighting_Car/src/hal/GpioInterface.cpp
VYRON_X_Fire_Fighting_Car/src/hal/GpioInterface.h
VYRON_X_Fire_Fighting_Car/src/hal/HardwareInterface.h
VYRON_X_Fire_Fighting_Car/src/hal/PwmInterface.cpp
VYRON_X_Fire_Fighting_Car/src/hal/PwmInterface.h
VYRON_X_Fire_Fighting_Car/src/hal/ServoInterface.cpp
VYRON_X_Fire_Fighting_Car/src/hal/ServoInterface.h
VYRON_X_Fire_Fighting_Car/src/hal/TimerInterface.h
VYRON_X_Fire_Fighting_Car/src/hal/UartInterface.cpp
VYRON_X_Fire_Fighting_Car/src/hal/UartInterface.h
VYRON_X_Fire_Fighting_Car/src/motors/MotorDriver.cpp
VYRON_X_Fire_Fighting_Car/src/motors/MotorDriver.h
VYRON_X_Fire_Fighting_Car/src/navigation/Navigator.cpp
VYRON_X_Fire_Fighting_Car/src/navigation/Navigator.h
VYRON_X_Fire_Fighting_Car/src/safety/SafetyManager.cpp
VYRON_X_Fire_Fighting_Car/src/safety/SafetyManager.h
VYRON_X_Fire_Fighting_Car/src/sensors/FlameSensors.cpp
VYRON_X_Fire_Fighting_Car/src/sensors/FlameSensors.h
VYRON_X_Fire_Fighting_Car/src/sensors/GasSensor.cpp
VYRON_X_Fire_Fighting_Car/src/sensors/GasSensor.h
VYRON_X_Fire_Fighting_Car/src/sensors/OptionalSensors.cpp
VYRON_X_Fire_Fighting_Car/src/sensors/OptionalSensors.h
VYRON_X_Fire_Fighting_Car/src/servo/NozzleServo.cpp
VYRON_X_Fire_Fighting_Car/src/servo/NozzleServo.h
VYRON_X_Fire_Fighting_Car/src/telemetry/Telemetry.cpp
VYRON_X_Fire_Fighting_Car/src/telemetry/Telemetry.h
VYRON_X_Fire_Fighting_Car/tests/host/Arduino.h
VYRON_X_Fire_Fighting_Car/tests/host/run_tests.sh
VYRON_X_Fire_Fighting_Car/tests/host/test_main.cpp
docs/PHASE_7_AUTHORITATIVE_BASE_RECONCILIATION_REPORT.md
platform/README.md
platform/docs/AI_PHONE_CALL_AUDIT.md
platform/docs/SUPABASE_ARCHIVE_SETUP.sql
platform/docs/dashboard.png
platform/run_tests.sh
platform/tests/__init__.py
platform/tests/test_archive.py
platform/tests/test_caller_auth.py
platform/tests/test_camera.py
platform/tests/test_cloud_ai.py
platform/tests/test_config.py
platform/tests/test_console_link.py
platform/tests/test_emergency_calls.py
platform/tests/test_hub.py
platform/tests/test_languages.py
platform/tests/test_mcp.py
platform/tests/test_media_sync.py
platform/tests/test_protocol.py
platform/tests/test_safety.py
platform/tests/test_server_http.py
platform/tests/test_settings.py
platform/tests/test_speech_to_text.py
platform/tests/test_telegram.py
platform/tests/test_telephony.py
platform/tests/test_voice.py
platform/tests/test_whatsapp.py
platform/vyron/__init__.py
platform/vyron/archive.py
platform/vyron/caller_auth.py
platform/vyron/camera.py
platform/vyron/cloud_ai.py
platform/vyron/config.py
platform/vyron/console_link.py
platform/vyron/device.py
platform/vyron/emergency_calls.py
platform/vyron/hub.py
platform/vyron/languages.py
platform/vyron/mcp.py
platform/vyron/media_sync.py
platform/vyron/protocol.py
platform/vyron/safety.py
platform/vyron/server.py
platform/vyron/settings.py
platform/vyron/telegram_bot.py
platform/vyron/telephony.py
platform/vyron/voice.py
platform/vyron/whatsapp.py
platform/web/app.js
platform/web/index.html
platform/web/style.css
```

The list above is the per-path inventory; all listed paths have matching blob
IDs across the two commits. The one mode difference is called out separately.
Relative to the inaccessible original SHA-1 backup, every file's provenance
and any original-only content remain **unknown**, not identical by assumption.

### Initial `main` root versus latest remote `main`

Commit `6089c50…` is a direct child of `0d4e413…` and changes two paths:

| Path | Change in latest `main` | Phase 8 handling |
|---|---|---|
| `LICENSE` | Added VYRON-X Public Attribution Non-Commercial License v1.1 | Preserved by rebasing Phase 8 onto `6089c50…`; no license text was removed |
| `README.md` | Adds license/attribution, non-commercial-use, AI/ML-training, third-party-boundary and safety terms | Merged with Phase 8 verification, audio, MCP and feature-status updates |

No firmware or platform implementation file changed in that remote advance.
The SHA-256 tree and parent were checked after fetch. The local Phase 8 branch
was then rebased onto the exact `6089c50…` tip; the upstream `LICENSE` is
present in that branch.

### Phase 5 branch versus Phase 7

The Phase 5 and Phase 7 branches share ancestor `f8002dcb…`; they are divergent
descendants, not independent roots. The complete diff from Phase 5 head to
Phase 7 contains 26 paths: 21 modified, four removed from the Phase 7 snapshot,
and one added by Phase 7. Those Phase 5-only artifacts remain reachable on the
remote Phase 5 branch and were not copied over current `main`.

Modified paths:

```text
README.md
VYRON_X_Fire_Fighting_Car/VYRON_X_Fire_Fighting_Car.ino
VYRON_X_Fire_Fighting_Car/docs/ARDUINO_COMPATIBILITY.md
VYRON_X_Fire_Fighting_Car/docs/BOARD_COMPATIBILITY.md
VYRON_X_Fire_Fighting_Car/docs/BOARD_SETUP.md
VYRON_X_Fire_Fighting_Car/docs/BUILD_GUIDE.md
VYRON_X_Fire_Fighting_Car/docs/BUILD_REPORT.md
VYRON_X_Fire_Fighting_Car/docs/FEATURE_MATRIX.md
VYRON_X_Fire_Fighting_Car/docs/ROADMAP.md
VYRON_X_Fire_Fighting_Car/docs/SAFETY.md
VYRON_X_Fire_Fighting_Car/docs/TESTING.md
VYRON_X_Fire_Fighting_Car/docs/TROUBLESHOOTING.md
VYRON_X_Fire_Fighting_Car/src/config/FeatureConfig.h
platform/README.md
platform/tests/test_hub.py
platform/tests/test_mcp.py
platform/tests/test_safety.py
platform/tests/test_server_http.py
platform/vyron/mcp.py
platform/vyron/safety.py
platform/vyron/server.py
```

Removed in Phase 7 relative to Phase 5:

```text
docs/PHASE_5_ACCEPTANCE_MATRIX.md
docs/PHASE_5_FINAL_COMPLETION_REPORT.md
docs/PHASE_5_FULL_REPOSITORY_AUDIT.md
docs/PHASE_5_IMPLEMENTATION_PLAN.md
```

Added in Phase 7:

```text
docs/PHASE_7_AUTHORITATIVE_BASE_RECONCILIATION_REPORT.md
```

No Phase 5 content was deleted by this task; its unique history and four
reports remain on the existing remote branch. Whether to merge those documents
into the current authoritative line is unresolved because they describe an
earlier project state and the original SHA-1 checkout is unavailable.

## Reconciliation decision and remaining ambiguity

- Current remote `main` was not rewritten, reset, or pushed to. Its normal
  advance from `0d4e413…` to `6089c50…` was fetched and incorporated locally.
- Phase 7 was preserved by creating the new remote recovery ref with a normal
  branch-creation push. Its exact SHA was verified after the push.
- `phase8/integration` is based on latest verified remote `main` `6089c50…`;
  Phase 7 remains independently recoverable.
- No source-level merge was needed between current `main` and Phase 7 because
  their file contents are identical. The executable-bit change is recorded.
- The Phase 5 branch remains separate. Its 26 path changes were not merged
  without evidence that they represent intended current behavior.
- The missing original checkout/backup prevents a complete comparison against
  that source. This is the primary unresolved provenance gap.
- Before any attempt to combine/rebase the two unrelated `main` histories, the
  repository owner must decide which history should become canonical. This
  audit makes no such history-changing proposal or operation.

## Integrity and worktree state

The working checkout uses SHA-256 Git object format. It began clean at
`0d4e413…`; `git fsck --full --no-reflogs` completed without errors before and
after implementation. The local `phase8/integration` commit was rebased onto
`6089c50…`; it does not alter remote `main`. The separate session recovery
clone is clean at `f8002dcb…`, with the Phase 7 and Phase 5 refs fetched and
`git fsck` successful. The historical SHA-1 backup was not modified or removed
by this task; it is unavailable to inspect.

Two unrelated untracked files, `CODE_OF_CONDUCT.md` and `CONTRIBUTING.md`, were
left untouched and excluded from the Phase 8 commit.
