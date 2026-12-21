# Phase 11 Feature Completion Matrix

Statuses are evidence-based: `COMPLETE`, `PARTIAL`, `NOT IMPLEMENTED`,
`NOT VERIFIED`, `BLOCKED`, and `NOT APPLICABLE`. Hardware and live-service
acceptance are separate from host tests and compilation.

## Feature status

| Area | Status | Evidence | Remaining evidence / blocker |
|---|---|---|---|
| Arduino firmware core and six target compiles | COMPLETE (software scope); NOT VERIFIED (hardware) | All six board compile jobs passed in Run #75 attempt 2 on baseline SHA `6f55127771f6ae27ff1db62a7c7636c2626d2467e8aee31da6abce82aa0b44ac`; 295 firmware host checks passed | Board revisions, pin/wiring/power, sensor calibration, thermal behavior and runtime stack margins need physical acceptance |
| Manual/assisted control and deterministic safety | PARTIAL | Platform SafetyGate and firmware command gate; tests cover limits, stale telemetry, emergency stop and refusal paths | Physical E-stop power removal, motor fault/stall and communication-loss acceptance; autonomous mode stays refused |
| Autonomous navigation | NOT IMPLEMENTED | Firmware and platform reject autonomous mode | Requires validated sensors, calibrated vehicle, deterministic motion control and controlled physical acceptance |
| Pump/suppression software | PARTIAL | Bounded manual test, firmware interlocks and host safety checks | Automatic discharge disabled; no validated fire classification, water/agent compatibility, flow/current sensors or physical acceptance |
| AI provider orchestration | PARTIAL | OpenAI/Gemini provider/fallback code and fake-transport tests; Phase 11 caps provider JSON responses at 2 MiB | Live credentials/provider behavior, operational monitoring and provider rate-limit/retry evidence |
| Camera/fire detection | PARTIAL (camera/advisory); NOT IMPLEMENTED (validated detector) | Optional camera preview/recording and advisory vision path | No licensed fire model, evaluation set, precision/recall/F1 evidence or physical camera verification; advisories cannot actuate |
| Browser speech/voice | PARTIAL | Browser recording and transcription path plus language-aware intent handling | Live API tests, comprehensive multilingual validation and streaming/barge-in behavior |
| Embedded I2S voice/audio | NOT IMPLEMENTED | Host audio foundation only | No chosen microphone/codec/speaker/pinout, ESP-IDF project, I2S/DMA driver or physical capture/playback |
| Python platform MCP | COMPLETE (automated protocol scope) | Authenticated MCP adapter, real service tools and Hub/SafetyGate command authority; prior SDK round trip documented | Re-run protocol interoperability on a current branch and live deployment acceptance |
| XiaoZhi embedded MCP | NOT IMPLEMENTED (integration); PARTIAL (reference source) | Third-party C++ sources are isolated from Arduino; MIT notice retained | No ESP-IDF app, compatible transport, authorization integration or target hardware |
| Dashboard and device link | PARTIAL | Authenticated API, SSE, serial acknowledgements, telemetry freshness and syntax/unit coverage | Browser/device end-to-end tests, remote TLS deployment and actual connected vehicle |
| Local archive and export | COMPLETE (software scope) | SQLite archive, export/delete and unit coverage | Operational retention/restore acceptance |
| Supabase/cloud sync | PARTIAL; live state NOT VERIFIED | Optional worker and deterministic tests | Live project, least-privilege policy/RLS, retry, backup/restore and offline-recovery evidence |
| Telegram/WhatsApp adapters | PARTIAL; live delivery NOT VERIFIED | Authorization/signature checks and tests; Phase 11 fixes WhatsApp queue-full retry dedupe and malformed text payload handling | Real test accounts, webhook deployment, delivery/retry results and monitoring |
| SIM800L | PARTIAL; hardware NOT VERIFIED | AT/SMS/call-state simulator tests | Modem/SIM/network, measured modem supply and verified audio gateway; emergency voice calling stays disabled |
| Secrets and transport security | PARTIAL | `.env` ignored, placeholders, settings masking/permissions, session/CSRF checks; Phase 11 Gitleaks current-tree scan has 0 findings and history has one documented synthetic fixture match | Embedded HTTP dashboard lacks TLS; production identity/rotation/deployment review |
| CI and test evidence | COMPLETE (software checks); NOT VERIFIED (hardware/live) | Main Run #75 attempt 2 and Phase 11 PR Runs #76/#77 passed all 8 jobs; local Phase 11 suite has 245 platform tests and 295 host checks | Physical and live-service checks remain |

## Weighted software completion score

The score intentionally remains **59/100**, using the Phase 10 weighting and
earned values. Phase 11 fixes improve reliability and resource bounds in
existing integrations; they do not prove new AI, hardware, cloud, or live
messaging capabilities.

| Category | Weight | Earned | Primary remaining evidence |
|---|---:|---:|---|
| Firmware and board support | 20 | 11 | Physical board/pin/power/stack verification |
| Safety, navigation and suppression | 20 | 11 | Autonomous mode, validated detection and physical safety acceptance |
| AI, camera and voice | 15 | 9 | Licensed evaluated fire model, live providers and embedded audio |
| SIM800L and telephony | 10 | 3 | Physical modem, carrier and compatible call audio |
| Dashboard and remote control | 10 | 8 | Connected vehicle and hardened remote TLS deployment |
| Cloud and database | 10 | 6 | Live project, policies, restore and recovery |
| Telegram and WhatsApp | 5 | 3 | Live account delivery and operational failure handling |
| Security and provisioning | 5 | 4 | Fresh secret scan, production transport/device identity and deployment review |
| Testing and documentation | 5 | 4 | Phase 11 PR CI and hardware/live acceptance evidence |
| **Total** | **100** | **59** | **Partial integration; no production/hardware completion claim** |

## Verification percentages

- Software evidence score: **59/100** (same conservative weighted method as
  Phase 10).
- Physical hardware acceptance performed: **0%**. No board/peripheral was
  available for acceptance testing.
- Production readiness: **not ready**.

## Dated correction (2026-12-21, Phase 12)

- PR #6 and PR #7 are both merged; the Phase 11 baseline SHA is
  `07deb363691ed4b3c4f3255a20f4f82a1cc1f9260fe5758b4040af19519ad6c9`.
- Actions Run #81 completed successfully (8/8 jobs) at that SHA.
- Phase 13 (PR #8) merged at `d8c2018` with CI run `50722223773` successful.
- The Phase 11 59/100 score and its status labels remain the historical
  Phase 11 result; Phase 12 evidence is in
  `PHASE_12_FEATURE_COMPLETION_MATRIX.md`.
