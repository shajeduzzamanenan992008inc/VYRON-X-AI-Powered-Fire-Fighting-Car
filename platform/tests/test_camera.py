import tempfile
import unittest
from unittest.mock import patch
from vyron.camera import CameraConfigError, CameraGateway

class FakeProcess:
    def __init__(self): self.pid=123; self.returncode=None; self.terminated=False
    def poll(self): return self.returncode
    def terminate(self): self.terminated=True; self.returncode=-15
    def wait(self,timeout=None): return self.returncode or 0
    def kill(self): self.returncode=-9

class CameraGatewayTests(unittest.TestCase):
    def test_source_schemes_are_limited(self):
        with self.assertRaises(CameraConfigError): CameraGateway("file:///etc/passwd")
        with self.assertRaises(CameraConfigError): CameraGateway("javascript://evil")
        self.assertTrue(CameraGateway("rtsp://192.168.1.10/stream").status()["configured"])
    def test_missing_camera_is_truthfully_reported(self):
        camera=CameraGateway("")
        try:
            self.assertFalse(camera.status()["configured"])
            self.assertFalse(camera.status()["frame_available"])
            self.assertIsNone(camera.get_frame())
        finally: camera.close()
    def test_recording_requires_configuration_and_ffmpeg(self):
        camera=CameraGateway("")
        try: self.assertEqual(camera.start_recording()["reason"],"camera_not_configured")
        finally: camera.close()
        camera=CameraGateway("rtsp://192.168.1.10/stream")
        try:
            with patch.object(camera,"_ffmpeg_path",return_value=None):
                self.assertEqual(camera.start_recording()["reason"],"ffmpeg_not_found")
        finally: camera.close()
    def test_recording_start_and_stop(self):
        with tempfile.TemporaryDirectory() as folder:
            camera=CameraGateway("rtsp://192.168.1.10/stream",media_dir=folder)
            fake=FakeProcess()
            with patch.object(camera,"_ffmpeg_path",return_value="/usr/bin/ffmpeg"), patch(
                "vyron.camera.subprocess.Popen",return_value=fake):
                self.assertTrue(camera.start_recording()["accepted"])
                self.assertTrue(camera.status()["recording"])
                self.assertTrue(camera.stop_recording()["accepted"])
                self.assertTrue(fake.terminated)
            camera.close()
    def test_recording_name_cannot_escape_media_directory(self):
        with tempfile.TemporaryDirectory() as folder:
            camera=CameraGateway("http://127.0.0.1/stream",media_dir=folder)
            self.assertIsNone(camera.recording_path("../../etc/passwd"))
            self.assertIsNone(camera.recording_path("anything.mp4"))
            camera.close()

if __name__=="__main__": unittest.main()
