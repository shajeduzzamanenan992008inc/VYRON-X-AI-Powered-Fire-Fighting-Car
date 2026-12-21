"""Phase 14 dashboard API tests: static assets, comms status, vision workflow."""

import http.client
import json
import tempfile
import threading
import unittest
from pathlib import Path

from vyron.archive import ArchiveStore, ArchiveWorker
from vyron.device import SimulatedDevice
from vyron.hub import Hub
from vyron.server import ASSETS_DIR, DashboardServer
from vyron.vision import (
    DetectorResult,
    FrameRejected,
    FrameMeta,
    TemporalValidator,
    VisionPipeline,
    jpeg_dimensions,
)

TOKEN = "phase14-test-token"
WEB_DIR = Path(__file__).resolve().parent.parent / "web"
MINIMAL_JPEG = (
    b"\xff\xd8\xff\xc0\x00\x11\x08\x00\x10\x00\x10\x03"
    b"\x01\x11\x00\x02\x11\x01\x03\x11\x01\xff\xd9"
)


class FakeDetector:
    def __init__(self, label="flame", confidence=0.92):
        self.label = label
        self.confidence = confidence

    @property
    def model_id(self):
        return "test-fixture-detector"

    @property
    def model_version(self):
        return "0.1.0"

    def detect(self, frame):
        return DetectorResult(self.label, self.confidence, self.model_id, self.model_version)

    def health(self):
        return {"ok": True, "fixture": True}


class FakeProvider:
    provider_name = "fake"

    def analyze_image(self, frame, telemetry=None, language="en"):
        return "Possible flame in view; human inspection required."


class FakeVoiceService:
    def __init__(self, provider=None):
        self.provider = provider


class FakeCamera:
    def get_frame(self):
        return MINIMAL_JPEG

    def status(self):
        return {"configured": True, "ffmpeg_available": True, "preview_running": True,
                "recording": False, "recordings": [], "last_error": ""}


def decoder(frame, meta):
    return meta.width, meta.height, bytes([100]) * (meta.width * meta.height)


class Phase14ServerFixture:
    def __init__(self, *, vision=None, voice_service=None, camera=None,
                 telegram_status=None, telegram_photo_sender=None,
                 with_archive=False):
        self.temp = tempfile.TemporaryDirectory()
        self.device = SimulatedDevice()
        self.device.connect()
        self.hub = Hub(self.device)
        self.store = None
        archive = None
        if with_archive:
            self.store = ArchiveStore(Path(self.temp.name) / "archive.sqlite3")
            archive = ArchiveWorker(self.store)
        self.server = DashboardServer(
            ("127.0.0.1", 0), self.hub, TOKEN, WEB_DIR,
            voice_service=voice_service, camera=camera, archive=archive,
            vision=vision, telegram_status=telegram_status,
            telegram_photo_sender=telegram_photo_sender,
        )
        self.port = self.server.server_address[1]
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.cookie = None
        self.csrf = None

    def login(self):
        status, raw, headers = self.request_raw(
            "POST", "/api/session", "{}",
            {"Content-Type": "application/json", "X-VYRON-Token": TOKEN,
             "Origin": "http://127.0.0.1:%d" % self.port},
            use_cookie=False,
        )
        assert status == 200, status
        self.csrf = json.loads(raw)["csrf_token"]
        self.cookie = headers.get("set-cookie").split(";", 1)[0]
        return self.csrf

    def request_raw(self, method, path, body=None, headers=None, use_cookie=True):
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        sent = {"Connection": "close"}
        sent.update(headers or {})
        if use_cookie and self.cookie:
            sent["Cookie"] = self.cookie
        connection.request(method, path, body, sent)
        response = connection.getresponse()
        raw = response.read()
        response_headers = {k.lower(): v for k, v in response.getheaders()}
        connection.close()
        return response.status, raw, response_headers

    def get(self, path, auth=True):
        headers = {}
        status, raw, response_headers = self.request_raw("GET", path, None, headers, use_cookie=auth)
        return status, raw, response_headers

    def post(self, path, payload, auth=True):
        headers = {"Content-Type": "application/json"}
        if auth and self.csrf:
            headers["X-VYRON-CSRF"] = self.csrf
            headers["Origin"] = "http://127.0.0.1:%d" % self.port
        status, raw, response_headers = self.request_raw(
            "POST", path, json.dumps(payload), headers, use_cookie=auth)
        return status, raw, response_headers

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.device.close()
        if self.store is not None:
            self.store.close()
        self.temp.cleanup()


class StaticAssetTest(unittest.TestCase):
    def setUp(self):
        self.fixture = Phase14ServerFixture()
        self.fixture.login()

    def tearDown(self):
        self.fixture.close()

    def test_logo_and_favicon_are_served(self):
        status, raw, headers = self.fixture.get("/assets/logo-wordmark.svg")
        self.assertEqual(status, 200)
        self.assertEqual(headers["content-type"], "image/svg+xml")
        self.assertTrue(((ASSETS_DIR / "logo-wordmark.svg").read_bytes()) == raw)
        status, raw, headers = self.fixture.get("/favicon.ico")
        self.assertEqual(status, 200)
        self.assertEqual(headers["content-type"], "image/x-icon")
        status, raw, headers = self.fixture.get("/assets/favicon.svg")
        self.assertEqual(status, 200)

    def test_index_references_existing_logo_asset(self):
        status, raw, _ = self.fixture.get("/")
        self.assertEqual(status, 200)
        html = raw.decode("utf-8")
        self.assertIn("/assets/favicon.svg", html)
        self.assertIn("../../assets/logo-wordmark.svg", html)
        # Browser path resolution from / and /index.html both map to /assets/logo-wordmark.svg.
        self.assertTrue((ASSETS_DIR / "logo-wordmark.svg").is_file())

    def test_asset_route_blocks_traversal_and_unknown_files(self):
        for path in (
            "/assets/../.env.example",
            "/assets/%2e%2e/.env.example",
            "/assets/unknown.png",
            "/assets/README-usage.md",
            "/assets/.gitignore",
            "/assets/subdir/logo.svg",
        ):
            status, _, _ = self.fixture.get(path)
            self.assertEqual(status, 404, path)
        status, _, _ = self.fixture.request_raw(
            "POST", "/assets/logo-wordmark.svg", "{}",
            {"Content-Type": "application/json", "X-VYRON-CSRF": self.fixture.csrf,
             "Origin": "http://127.0.0.1:%d" % self.fixture.port},
        )
        self.assertEqual(status, 405)


class CommunicationsStatusTest(unittest.TestCase):
    def test_default_status_reports_not_configured_and_requires_auth(self):
        fixture = Phase14ServerFixture(with_archive=True)
        try:
            status, _, _ = fixture.get("/api/telegram/status", auth=False)
            self.assertEqual(status, 401)
            status, _, _ = fixture.get("/api/whatsapp/status", auth=False)
            self.assertEqual(status, 401)
            fixture.login()
            status, raw, _ = fixture.get("/api/telegram/status")
            self.assertEqual(status, 200)
            data = json.loads(raw)
            self.assertFalse(data["configured"])
            self.assertFalse(data["polling_running"])
            self.assertEqual(data["authorised_chats"], 0)
            self.assertIn("notifier", data)
            self.assertEqual(fixture.get("/api/telegram/status", auth=False)[0], 401)
            status, raw, _ = fixture.get("/api/whatsapp/status")
            self.assertEqual(status, 200)
            self.assertFalse(json.loads(raw)["configured"])
            # No telephony manager on this fixture: the endpoint reports unavailable.
            status, raw, _ = fixture.get("/api/telephony")
            self.assertEqual(status, 503)
            status, raw, _ = fixture.get("/api/archive/status")
            self.assertEqual(status, 200)
            self.assertFalse(json.loads(raw)["cloud_enabled"])
        finally:
            fixture.close()

    def test_injected_telegram_status_is_exposed(self):
        payload = {
            "configured": True, "polling_running": True, "authorised_chats": 2,
            "error": "",
            "notifier": {"configured": True, "worker_running": True,
                         "allowed_recipients": 2, "queue_depth": 0,
                         "sent": 5, "failed": 1, "dropped": 0, "deduplicated": 2},
        }
        fixture = Phase14ServerFixture(telegram_status=lambda: payload)
        try:
            fixture.login()
            status, raw, _ = fixture.get("/api/telegram/status")
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(raw), payload)
        finally:
            fixture.close()


class VisionWorkflowTest(unittest.TestCase):
    def _fixture(self, detector=None):
        pipeline = VisionPipeline(
            detector=detector,
            temporal=TemporalValidator(window=3, confirm_frames=2, release_frames=1),
            decoder=decoder,
            model_status={"status": "LOADED" if detector else "NOT_CONFIGURED",
                          "available": bool(detector), "reason": "", "validated": False},
        )
        fixture = Phase14ServerFixture(
            vision=pipeline,
            voice_service=FakeVoiceService(FakeProvider()),
            camera=FakeCamera(),
            with_archive=True,
        )
        fixture.login()
        return fixture

    def test_jpeg_dimensions_parser(self):
        self.assertEqual(jpeg_dimensions(MINIMAL_JPEG), (16, 16))
        for bad in (b"", b"not-a-jpeg", b"\xff\xd8\xff\xd9", b"\xff\xd8\xff\xc0\x00\x02\xff\xd9"):
            with self.assertRaises(FrameRejected):
                jpeg_dimensions(bad)

    def test_advisory_without_detector_records_history_but_cannot_confirm(self):
        fixture = self._fixture(detector=None)
        try:
            status, raw, _ = fixture.post("/api/camera/analyze", {})
            self.assertEqual(status, 200)
            data = json.loads(raw)
            self.assertTrue(data["advisory_only"])
            self.assertEqual(data["actuator_action"], "none")
            event = data["fire_detection"]["event"]
            self.assertFalse(event["accepted"])
            self.assertEqual(event["state"], "model_unavailable")
            self.assertEqual(data["fire_detection"]["model"]["status"], "NOT_CONFIGURED")
            status, raw, _ = fixture.get("/api/vision/history")
            self.assertEqual(status, 200)
            history = json.loads(raw)
            self.assertEqual(len(history["events"]), 1)
            self.assertEqual(history["authority"], "advisory_only")
            status, _, _ = fixture.post("/api/vision/confirm", {
                "decision": "fire_observed", "frame_id": event["frame_id"],
            })
            self.assertEqual(status, 409)
        finally:
            fixture.close()

    def test_detection_history_and_human_confirmation_workflow(self):
        fixture = self._fixture(detector=FakeDetector())
        try:
            events = []
            for _ in range(3):
                status, raw, _ = fixture.post("/api/camera/analyze", {})
                self.assertEqual(status, 200)
                events.append(json.loads(raw)["fire_detection"]["event"])
            last = events[-1]
            self.assertTrue(last["accepted"])
            self.assertEqual(last["state"], "confirmed")
            self.assertEqual(last["label"], "flame")
            self.assertEqual(last["authority"], "advisory_only")
            self.assertEqual(events[0]["state"], "monitoring")

            # Mismatched decision and invalid decision are rejected.
            status, _, _ = fixture.post("/api/vision/confirm", {
                "decision": "smoke_observed", "frame_id": last["frame_id"],
            })
            self.assertEqual(status, 409)
            status, _, _ = fixture.post("/api/vision/confirm", {
                "decision": "launch_rocket", "frame_id": last["frame_id"],
            })
            self.assertEqual(status, 400)

            status, raw, _ = fixture.post("/api/vision/confirm", {
                "decision": "fire_observed", "frame_id": last["frame_id"],
                "note": "Operator saw flames near the left wheel",
            })
            self.assertEqual(status, 200)
            confirmation = json.loads(raw)
            self.assertTrue(confirmation["accepted"])
            self.assertTrue(confirmation["advisory_only"])
            self.assertEqual(confirmation["actuator_action"], "none")
            self.assertTrue(confirmation["record_id"])
            self.assertEqual(confirmation["confirmation"]["authority"], "advisory_only")

            status, raw, _ = fixture.get("/api/vision/history?limit=10")
            history = json.loads(raw)
            self.assertEqual(len(history["confirmations"]), 1)
            self.assertEqual(history["confirmations"][0]["decision"], "fire_observed")
            self.assertEqual(len(history["events"]), 3)

            records = fixture.store.list_records("vision.human_confirmation")
            self.assertEqual(records["total"], 1)
            payload = records["records"][0]["payload"]
            self.assertEqual(payload["decision"], "fire_observed")
            self.assertEqual(payload["authority"], "advisory_only")
            self.assertEqual(payload["actuator_action"], "none")

            # No actuator command was submitted by analysis or confirmation.
            commands = [
                event for event in fixture.hub.events(0)
                if event.get("kind") in ("command.accepted", "command.rejected")
            ]
            self.assertEqual(commands, [])
        finally:
            fixture.close()

    def test_vision_history_limit_is_bounded_and_validated(self):
        fixture = self._fixture(detector=None)
        try:
            status, _, _ = fixture.get("/api/vision/history?limit=abc")
            self.assertEqual(status, 400)
            status, raw, _ = fixture.get("/api/vision/history?limit=9999")
            self.assertEqual(status, 200)
            self.assertEqual(json.loads(raw)["events"], [])
            status, _, _ = fixture.get("/api/vision/history", auth=False)
            self.assertEqual(status, 401)
            status, _, _ = fixture.post("/api/vision/confirm", {"decision": "false_alarm"}, auth=False)
            self.assertEqual(status, 401)
        finally:
            fixture.close()


class TelegramPhotoEndpointTest(unittest.TestCase):
    def test_snapshot_is_queued_for_telegram_as_advisory_evidence(self):
        sent = []

        def sender(frame, caption):
            sent.append((frame, caption))
            return True

        fixture = Phase14ServerFixture(
            camera=FakeCamera(), telegram_photo_sender=sender, with_archive=True)
        try:
            fixture.login()
            self.assertEqual(fixture.get("/api/telegram/photo")[0], 405)
            status, raw, _ = fixture.post("/api/telegram/photo", {})
            self.assertEqual(status, 202)
            data = json.loads(raw)
            self.assertTrue(data["queued"])
            self.assertTrue(data["advisory_only"])
            self.assertEqual(data["actuator_action"], "none")
            self.assertEqual(len(sent), 1)
            self.assertEqual(sent[0][0], MINIMAL_JPEG)
            self.assertIn("advisory evidence only", sent[0][1])
            status, raw, _ = fixture.post("/api/telegram/photo", {"caption": "Operator snapshot"})
            self.assertEqual(status, 202)
            self.assertEqual(sent[1][1], "Operator snapshot")
            records = fixture.store.list_records("telegram.evidence_queued")
            self.assertEqual(records["total"], 2)
            status, _, _ = fixture.post("/api/telegram/photo", {"caption": "x" * 1025})
            self.assertEqual(status, 400)
            status, _, _ = fixture.post("/api/telegram/photo", {}, auth=False)
            self.assertEqual(status, 401)
        finally:
            fixture.close()

    def test_photo_delivery_unavailable_without_telegram_or_camera(self):
        fixture = Phase14ServerFixture(camera=FakeCamera())
        try:
            fixture.login()
            status, raw, _ = fixture.post("/api/telegram/photo", {})
            self.assertEqual(status, 503)
            self.assertIn("Telegram is not configured", json.loads(raw)["error"])
        finally:
            fixture.close()
        fixture = Phase14ServerFixture(camera=None, telegram_photo_sender=lambda frame, caption: True)
        try:
            fixture.login()
            status, raw, _ = fixture.post("/api/telegram/photo", {})
            self.assertEqual(status, 503)
            self.assertIn("camera", json.loads(raw)["error"].lower())
        finally:
            fixture.close()


if __name__ == "__main__":
    unittest.main()
