# Phase 10 Implementation Tracker

Status definitions: **DONE** means verified in this environment;
**PARTIAL** means code exists but lacks a required integration or verification;
**BLOCKED** means safe completion requires unavailable hardware, accounts,
upstream dependencies or administrative action. A build or mock is not physical
verification.

| Work item | Status | Implementation / evidence | Remaining work |
|---|---|---|---|
| Verify authoritative base | DONE | `origin/main` fetched; Phase 10 branch created from `ea7730df75e977126ec1f2b8029bf5d5683dc8ab5eb8709cfe327a5df0d1722f`; initial worktree clean | Re-fetch before delivery and reassess if `main` moved |
| Preserve dangling history | DONE | Same-tree dangling commit preserved at local `recovery/phase10-dangling-08c5d3f`; existing Phase 5/7/8 recovery refs retained | Do not delete recovery refs or backup artifacts without authorization |
| Compare older source states | PARTIAL | Phase 5 snapshot available and diffable (55 path changes); Phase 7 report available | Original SHA-1 checkout and complete recovery backup unavailable; no claim of full source reconciliation |
| Repository architecture/dependency audit | DONE | Inventory, feature states, workflows, missing manifests/models and service dependencies recorded in the initial audit and dependency map | Update evidence if new hardware/services are provisioned |
| Repair Arduino build regression | DONE | XiaoZhi/ESP-IDF `.cc` sources are guarded from Arduino compilation; all six sequential board builds passed | Embedded ESP-IDF build remains unavailable because its project/framework dependencies are absent |
| Harden embedded MCP source | PARTIAL | Default-deny trusted transport authorization for user-only tools, gate their discovery, reject undeclared arguments, set `additionalProperties: false`, cap string requests at 8 KiB and validate legacy vision configuration | No embedded transport, ESP-IDF project or direct MCP unit-test harness; exercise only after those exist |
| Preserve third-party attribution | DONE | `docs/THIRD_PARTY_NOTICES.md` includes upstream XiaoZhi MIT notice, source reference and archive SHA-256 | Re-check notices if source files change |
| Organize assets | DONE | Existing dashboard screenshot moved to root `assets/dashboard.png`; README references updated | No model weights or evaluation dataset exist |
| Platform and firmware host tests | DONE | Platform suite: 241 passed; firmware host suite: 295 checks, 0 failures | Hardware behavior remains unverified |
| Dashboard syntax and diff validation | DONE | `node --check platform/web/app.js`; `git diff --check` | Browser and live-device acceptance remain |
| Six board builds | DONE (compile only) | Initial matrix reproduced failure from missing XiaoZhi/ESP-IDF headers/C++ library support; all six fresh sequential builds pass after isolation | No physical board validation; UNO/Nano warn of low RAM |
| Secret scanning | DONE (finding documented) | Gitleaks 8.30.1 current-tree scan found no matches; 85-commit history scan found one synthetic test-fixture match, documented in the security audit; `.env` absent and ignored | Historical fixture remains in the test history; no credential value is reproduced |
| CI root cause | DONE | Latest run annotations confirm account billing/spending admission failure before runner startup | Repository owner must resolve GitHub billing/spending configuration before Actions can run |
| Embedded audio hardware | BLOCKED | Host audio foundation exists | Select board, microphone, codec, speaker and pins; implement I2S/DMA/streaming and perform controlled physical acceptance |
| Fire/smoke detection | BLOCKED | Camera preview/advisory pathway only | Obtain a licensed, versioned model and evaluation data; validate precision/recall and failure handling before any actuation |
| Autonomous navigation | BLOCKED | Deterministic manual/assisted controls and fail-safe gates exist; autonomous mode refused | Sensor calibration, E-stop, motors, obstacle and communication-loss physical tests; keep disabled until accepted |
| Automatic suppression | BLOCKED | Bounded manual pump test and interlocks exist; automatic discharge blocked | Validate fire class/agent compatibility, tank/flow/pump health and physical dry-run/interlock procedures |
| SIM800L voice calls | BLOCKED | AT/SMS/incoming-call control tested with host simulator | Compatible modem, SIM/network and verified audio gateway; emergency calling remains disabled |
| Live cloud/messaging/AI | BLOCKED | Optional service adapters and deterministic tests exist | Provision test accounts/credentials securely and verify live delivery, RLS, retries, export, deletion and recovery |
| Physical acceptance and production release | BLOCKED | Safety documentation and capability reporting exist | Qualified review, controlled bench/physical test evidence, deployment security/TLS and applicable certification |

## Delivery rule

The feature matrix and final report must distinguish source implementation,
automated host tests, board compilation, live-service verification and physical
acceptance. A feature remains **PARTIAL** or **BLOCKED** until its required
evidence exists.
