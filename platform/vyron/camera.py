"""Optional RTSP/HTTP preview and local MP4 recording gateway.

Camera URLs and embedded credentials remain server-side. No fire-classification
or automatic pump/motion control is performed by this gateway.
"""
from __future__ import annotations
import os, re, shutil, subprocess, threading, time, uuid  # nosec B404
from pathlib import Path
from urllib.parse import urlsplit

class CameraConfigError(RuntimeError): pass

class CameraGateway:
    def __init__(self, source_url="", media_dir="platform/data/media",
                 ffmpeg="ffmpeg", segment_seconds=60):
        self.source_url=str(source_url or "").strip()
        self.media_dir=Path(media_dir).expanduser().resolve()
        self.ffmpeg=str(ffmpeg or "ffmpeg").strip() or "ffmpeg"
        self.segment_seconds=max(10,min(int(segment_seconds),3600))
        self._lock=threading.RLock()
        self._preview_process=None; self._record_process=None; self._reader=None
        self._frame=b""; self._frame_at=0.0; self._last_error=""
        self._record_started_at=0.0; self._closed=False
        if self.source_url:
            parsed=urlsplit(self.source_url)
            if parsed.scheme not in ("rtsp","rtsps","http","https") or not parsed.hostname:
                raise CameraConfigError("camera URL must be RTSP(S) or HTTP(S)")
            if parsed.port is not None and not 1 <= parsed.port <= 65535:
                raise CameraConfigError("camera URL port is invalid")

    @classmethod
    def from_env(cls, env=None):
        env=os.environ if env is None else env
        return cls(env.get("VYRON_CAMERA_URL",""),
                   env.get("VYRON_MEDIA_DIR","platform/data/media"),
                   env.get("VYRON_FFMPEG_PATH","ffmpeg"),
                   int(env.get("VYRON_VIDEO_SEGMENT_SECONDS") or 60))

    def _ffmpeg_path(self):
        return shutil.which(self.ffmpeg) if os.path.sep not in self.ffmpeg else (
            self.ffmpeg if Path(self.ffmpeg).is_file() else None)

    def _input_args(self):
        args=[self._ffmpeg_path() or self.ffmpeg,"-hide_banner","-loglevel","error"]
        if self.source_url.startswith(("rtsp://","rtsps://")):
            args += ["-rtsp_transport","tcp"]
        return args+["-i",self.source_url]

    def _ensure_preview(self):
        with self._lock:
            if self._closed or not self.source_url: return False
            if self._preview_process is not None and self._preview_process.poll() is None:
                return True
            executable=self._ffmpeg_path()
            if not executable:
                self._last_error="FFmpeg executable not found"; return False
            args=self._input_args()+[
                "-an","-vf","fps=2,scale=800:-2","-q:v","5",
                "-f","image2pipe","-vcodec","mjpeg","pipe:1"]
            try:
                process=subprocess.Popen(args,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,  # nosec B603
                    stdin=subprocess.DEVNULL,bufsize=0)
                self._preview_process=process
                self._reader=threading.Thread(target=self._read_frames,args=(process,),
                    name="vyron-camera-preview",daemon=True)
                self._reader.start(); self._last_error=""
                return True
            except OSError as error:
                self._last_error="cannot start FFmpeg: "+type(error).__name__
                self._preview_process=None; return False

    def _read_frames(self, process):
        buffer=bytearray()
        try:
            while process.poll() is None:
                chunk=process.stdout.read(4096) if process.stdout else b""
                if not chunk: break
                buffer.extend(chunk)
                while True:
                    start=buffer.find(b"\xff\xd8")
                    end=buffer.find(b"\xff\xd9",start+2) if start>=0 else -1
                    if start<0:
                        if len(buffer)>1: del buffer[:-1]
                        break
                    if end<0:
                        if start: del buffer[:start]
                        if len(buffer)>8*1024*1024: buffer.clear()
                        break
                    frame=bytes(buffer[start:end+2]); del buffer[:end+2]
                    with self._lock:
                        self._frame=frame; self._frame_at=time.monotonic(); self._last_error=""
        except (OSError,ValueError): pass
        finally:
            with self._lock:
                if self._preview_process is process and process.poll() is not None and not self._closed:
                    self._last_error="camera stream ended or FFmpeg failed"

    def get_frame(self):
        if not self._ensure_preview(): return None
        with self._lock:
            if not self._frame or time.monotonic()-self._frame_at>10: return None
            return self._frame

    def start_recording(self):
        with self._lock:
            if not self.source_url: return {"accepted":False,"reason":"camera_not_configured"}
            if self._record_process is not None and self._record_process.poll() is None:
                return {"accepted":False,"reason":"already_recording"}
            executable=self._ffmpeg_path()
            if not executable:
                self._last_error="FFmpeg executable not found"
                return {"accepted":False,"reason":"ffmpeg_not_found"}
            self.media_dir.mkdir(parents=True,exist_ok=True)
            base=self.media_dir/("vyron_"+time.strftime("%Y%m%d_%H%M%S",time.gmtime())+"_"+uuid.uuid4().hex[:8])
            output=str(base)+"_%03d.mp4"
            args=self._input_args()+[
                "-map","0:v:0","-an","-c:v","copy","-f","segment",
                "-segment_time",str(self.segment_seconds),"-reset_timestamps","1",
                "-segment_format","mp4",output]
            try:
                self._record_process=subprocess.Popen(args,stdout=subprocess.DEVNULL,  # nosec B603
                    stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL)
            except OSError as error:
                self._last_error="cannot start recorder: "+type(error).__name__
                self._record_process=None
                return {"accepted":False,"reason":"ffmpeg_start_failed"}
            self._record_started_at=time.time(); self._last_error=""
            return {"accepted":True,"pid":self._record_process.pid,"started_at":self._record_started_at}

    def stop_recording(self):
        with self._lock:
            process=self._record_process
            if process is None: return {"accepted":False,"reason":"not_recording"}
            if process.poll() is None: process.terminate()
        try: process.wait(timeout=8)
        except subprocess.TimeoutExpired:
            process.kill(); process.wait(timeout=3)
        with self._lock:
            self._record_process=None; started=self._record_started_at; self._record_started_at=0.0
            self._last_error="" if process.returncode in (0,-15,255) else "FFmpeg recorder exited abnormally"
        return {"accepted":True,"duration_seconds":max(0,time.time()-started),
                "recordings":self.list_recordings()}

    def list_recordings(self):
        if not self.media_dir.exists(): return []
        files=sorted(self.media_dir.glob("vyron_*.mp4"),key=lambda p:p.stat().st_mtime,reverse=True)
        result=[]
        for path in files[:200]:
            try:
                stat=path.stat()
                result.append({"name":path.name,"size_bytes":stat.st_size,
                               "modified_at":int(stat.st_mtime*1000)})
            except OSError: pass
        return result

    def recording_path(self,name):
        if not re.fullmatch(r"vyron_[0-9]{8}_[0-9]{6}_[a-f0-9]{8}_[0-9]{3}\.mp4",name or ""):
            return None
        path=(self.media_dir/name).resolve()
        try: path.relative_to(self.media_dir.resolve())
        except ValueError: return None
        return path if path.is_file() else None

    def status(self):
        with self._lock:
            preview=self._preview_process; recorder=self._record_process
            age=time.monotonic()-self._frame_at if self._frame_at else None
            return {"configured":bool(self.source_url),"ffmpeg_available":bool(self._ffmpeg_path()),
                    "preview_running":bool(preview and preview.poll() is None),
                    "frame_available":bool(self._frame and age is not None and age<10),
                    "frame_age_seconds":round(age,2) if age is not None else None,
                    "recording":bool(recorder and recorder.poll() is None),
                    "record_started_at":self._record_started_at or None,
                    "recordings":self.list_recordings(),"last_error":self._last_error}

    def close(self):
        self.stop_recording()
        with self._lock:
            self._closed=True; process=self._preview_process
            if process is not None and process.poll() is None: process.terminate()
        if process is not None:
            try: process.wait(timeout=3)
            except subprocess.TimeoutExpired: process.kill()
        if self._reader is not None: self._reader.join(timeout=2)
