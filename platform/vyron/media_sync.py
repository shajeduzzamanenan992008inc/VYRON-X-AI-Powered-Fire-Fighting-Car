"""Resumable Supabase Storage upload for completed VYRON-X media files.

The worker only uploads closed, stable video files from the configured media
directory. TUS uploads use bounded chunks and are retryable after network loss.
"""
from __future__ import annotations

import base64
import json
import os
import re
import sqlite3
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from urllib.parse import urljoin, urlsplit


class MediaSyncConfigError(RuntimeError):
    pass


class MediaSyncError(RuntimeError):
    pass


def _header(headers, name, default=""):
    wanted = name.lower()
    for key, value in (headers or {}).items():
        if str(key).lower() == wanted:
            return value
    return default


class SupabaseStorageClient:
    """Server-only Supabase Storage TUS client using a Secret/service_role key."""

    CHUNK_SIZE = 6 * 1024 * 1024

    def __init__(self, project_url, secret_key, bucket, transport=None):
        parsed = urlsplit(str(project_url or "").strip())
        if parsed.scheme != "https" or not parsed.hostname:
            raise MediaSyncConfigError("SUPABASE_URL must be an HTTPS project URL")
        self.secret_key = str(secret_key or "").strip()
        if self.secret_key.startswith(("sb_publishable_", "sb_anon_")):
            raise MediaSyncConfigError("Storage sync requires a server-side Secret key")
        if self.secret_key.startswith("eyJ"):
            try:
                payload = self.secret_key.split(".")[1]
                decoded = base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
                role = json.loads(decoded.decode("utf-8")).get("role")
            except Exception:
                role = None
            if role != "service_role":
                raise MediaSyncConfigError("legacy Supabase JWT must have the service_role claim")
        elif not self.secret_key.startswith("sb_secret_"):
            raise MediaSyncConfigError("use an sb_secret_ key or a legacy service_role JWT")
        self.bucket = str(bucket or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,62}", self.bucket):
            raise MediaSyncConfigError("Supabase media bucket name is invalid")
        host = parsed.hostname
        if host.endswith(".supabase.co") and not host.endswith(".storage.supabase.co"):
            host = host[:-len(".supabase.co")] + ".storage.supabase.co"
        self.base_url = "https://" + host
        if parsed.port:
            self.base_url += ":" + str(parsed.port)
        self.endpoint = self.base_url + "/storage/v1/upload/resumable"
        self._transport = transport or self._request

    def _headers(self):
        result = {"apikey": self.secret_key}
        # New sb_secret keys are opaque API keys, not JWT bearer tokens.
        if self.secret_key.startswith("eyJ"):
            result["Authorization"] = "Bearer " + self.secret_key
        return result

    def _send(self, method, url, headers, body=None):
        return self._transport(method, url, {**self._headers(), **headers}, body)

    def _request(self, method, url, headers, body=None):
        request = urllib.request.Request(
            url, data=body, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(request, timeout=120) as response:  # nosec B310
                return response.status, dict(response.headers.items()), response.read()
        except urllib.error.HTTPError as error:
            return error.code, dict(error.headers.items()), error.read()
        except (urllib.error.URLError, TimeoutError, OSError) as error:
            raise MediaSyncError("Supabase Storage request failed: " + type(error).__name__) from None

    @staticmethod
    def _b64(value):
        return base64.b64encode(str(value).encode("utf-8")).decode("ascii")

    def _metadata(self, object_name, size):
        values = {
            "bucketName": self.bucket,
            "objectName": object_name,
            "contentType": "video/mp4",
            "cacheControl": "3600",
            "metadata": json.dumps({"source": "VYRON-X", "size_bytes": size}),
        }
        return ",".join(key + " " + self._b64(value) for key, value in values.items())

    def upload_file(self, local_path, object_name):
        path = Path(local_path).resolve()
        if not path.is_file():
            raise MediaSyncError("media file does not exist")
        safe_name = str(object_name).replace("\\", "/").strip("/")
        if (not safe_name or safe_name.startswith("/") or
                any(part in ("", ".", "..") for part in safe_name.split("/")) or
                any(ord(ch) < 32 for ch in safe_name)):
            raise MediaSyncError("invalid Storage object path")
        size = path.stat().st_size
        if size <= 0:
            raise MediaSyncError("cannot upload an empty media file")
        if size > 5 * 1024 * 1024 * 1024:
            raise MediaSyncError("media file exceeds the 5 GB Storage upload ceiling")

        create_headers = {
            "Tus-Resumable": "1.0.0",
            "Upload-Length": str(size),
            "Upload-Metadata": self._metadata(safe_name, size),
            "x-upsert": "true",
        }
        status, response_headers, _ = self._send(
            "POST", self.endpoint, create_headers, b""
        )
        if status not in (201,):
            raise MediaSyncError("Supabase TUS session creation returned HTTP %d" % status)
        location = _header(response_headers, "Location")
        if not location:
            raise MediaSyncError("Supabase TUS response did not include an upload URL")
        upload_url = urljoin(self.endpoint, location)
        parsed_upload = urlsplit(upload_url)
        expected_host = urlsplit(self.base_url).hostname
        if parsed_upload.scheme != "https" or parsed_upload.hostname != expected_host:
            raise MediaSyncError("Supabase returned an unexpected TUS upload host")

        offset = 0
        with path.open("rb") as source:
            while offset < size:
                source.seek(offset)
                chunk = source.read(min(self.CHUNK_SIZE, size - offset))
                if not chunk:
                    raise MediaSyncError("local media file ended before its expected size")
                attempts = 0
                while True:
                    attempts += 1
                    try:
                        status, headers, _ = self._send(
                            "PATCH", upload_url,
                            {
                                "Tus-Resumable": "1.0.0",
                                "Upload-Offset": str(offset),
                                "Content-Type": "application/offset+octet-stream",
                            },
                            chunk,
                        )
                    except MediaSyncError:
                        if attempts >= 3:
                            raise
                        time.sleep(attempts)
                        continue
                    if status == 204:
                        new_offset = _header(headers, "Upload-Offset")
                        offset = int(new_offset) if new_offset else offset + len(chunk)
                        break
                    if status == 409 and attempts < 3:
                        head_status, head_headers, _ = self._send(
                            "HEAD", upload_url, {"Tus-Resumable": "1.0.0"}, None
                        )
                        if head_status not in (200, 204):
                            raise MediaSyncError("TUS resume check returned HTTP %d" % head_status)
                        resumed_offset = int(_header(head_headers, "Upload-Offset", "0"))
                        if resumed_offset > offset:
                            offset = resumed_offset
                            break
                        if attempts >= 3:
                            raise MediaSyncError("TUS server made no progress after repeated conflicts")
                    if attempts >= 3:
                        raise MediaSyncError("Supabase TUS chunk returned HTTP %d" % status)
                    time.sleep(attempts)
                if offset > size:
                    raise MediaSyncError("Supabase reported an invalid upload offset")
        return {"bucket": self.bucket, "object_name": safe_name, "size_bytes": size}

    def delete_object(self, object_name):
        safe_name = str(object_name or "").strip("/")
        if (not safe_name or any(part in ("", ".", "..") for part in safe_name.split("/"))):
            raise MediaSyncError("invalid Storage object path")
        url = self.base_url + "/storage/v1/object/" + urllib.parse.quote(self.bucket, safe="")
        body = json.dumps({"prefixes": [safe_name]}).encode("utf-8")
        status, _, _ = self._send(
            "DELETE", url, {"Content-Type": "application/json"}, body
        )
        if status not in (200, 204):
            raise MediaSyncError("Supabase Storage delete returned HTTP %d" % status)


class MediaSyncWorker:
    """Upload completed MP4 files once they are stable on local storage."""

    def __init__(self, media_dir, database_path, client: SupabaseStorageClient | None,
                 archive_store=None, stable_age_seconds=90, scan_interval_seconds=15):
        self.media_dir = Path(media_dir).expanduser().resolve()
        self.database_path = Path(database_path).expanduser().resolve()
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.client = client
        self.archive_store = archive_store
        self.stable_age_seconds = max(5, int(stable_age_seconds))
        self.scan_interval_seconds = max(5, int(scan_interval_seconds))
        self._stop = threading.Event()
        self._thread = None
        self._lock = threading.Lock()
        self._last_error = ""
        self._last_upload_ms = 0
        self._db_lock = threading.RLock()
        self._db = sqlite3.connect(str(self.database_path), timeout=15, check_same_thread=False)
        self._db.execute("PRAGMA journal_mode=WAL")
        self._db.execute("""
            CREATE TABLE IF NOT EXISTS media_sync (
                local_path TEXT PRIMARY KEY,
                size_bytes INTEGER NOT NULL,
                mtime_ns INTEGER NOT NULL,
                cloud_object TEXT NOT NULL,
                synced_at_ms INTEGER,
                last_error TEXT
            )
        """)
        self._db.commit()

    def start(self):
        if self.client is None or (self._thread and self._thread.is_alive()):
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="vyron-media-sync", daemon=True)
        self._thread.start()

    def _was_uploaded(self, path, size, mtime_ns):
        with self._db_lock:
            row = self._db.execute(
                "SELECT size_bytes,mtime_ns,synced_at_ms FROM media_sync WHERE local_path=?",
                (str(path),),
            ).fetchone()
        return bool(row and row[0] == size and row[1] == mtime_ns and row[2])

    def _mark(self, path, size, mtime_ns, object_name, synced, error=""):
        with self._db_lock:
            self._db.execute(
                """INSERT INTO media_sync(local_path,size_bytes,mtime_ns,cloud_object,synced_at_ms,last_error)
                   VALUES(?,?,?,?,?,?)
                   ON CONFLICT(local_path) DO UPDATE SET
                     size_bytes=excluded.size_bytes,mtime_ns=excluded.mtime_ns,
                     cloud_object=excluded.cloud_object,synced_at_ms=excluded.synced_at_ms,
                     last_error=excluded.last_error""",
                (str(path), size, mtime_ns, object_name, int(time.time() * 1000) if synced else None,
                 str(error)[:240]),
            )
            self._db.commit()

    def scan_once(self):
        self.media_dir.mkdir(parents=True, exist_ok=True)
        now = time.time()
        for path in sorted(self.media_dir.glob("vyron_*.mp4")):
            try:
                resolved = path.resolve()
                try:
                    resolved.relative_to(self.media_dir)
                except ValueError:
                    continue
                stat = resolved.stat()
                if not resolved.is_file() or now - stat.st_mtime < self.stable_age_seconds:
                    continue
                path = resolved
                if self._was_uploaded(path, stat.st_size, stat.st_mtime_ns):
                    continue
                relative = time.strftime("%Y/%m", time.gmtime(stat.st_mtime))
                object_name = "recordings/" + relative + "/" + path.name
                try:
                    result = self.client.upload_file(path, object_name)
                    self._mark(path, stat.st_size, stat.st_mtime_ns, object_name, True)
                    with self._lock:
                        self._last_upload_ms = int(time.time() * 1000)
                        self._last_error = ""
                    if self.archive_store is not None:
                        self.archive_store.record("media.cloud_uploaded", {
                            "file_name": path.name, "size_bytes": result["size_bytes"],
                            "bucket": result["bucket"], "object_name": object_name,
                        })
                except Exception as error:
                    self._mark(path, stat.st_size, stat.st_mtime_ns, object_name, False,
                               type(error).__name__)
                    with self._lock:
                        self._last_error = "media upload: " + type(error).__name__
            except OSError:
                continue

    def delete_recording(self, filename):
        if not re.fullmatch(r"vyron_[0-9]{8}_[0-9]{6}_[a-f0-9]{8}_[0-9]{3}\.mp4", str(filename or "")):
            raise MediaSyncError("invalid recording filename")
        path = (self.media_dir / filename).resolve()
        try:
            path.relative_to(self.media_dir)
        except ValueError:
            raise MediaSyncError("recording path escapes media directory") from None
        if not path.is_file():
            raise MediaSyncError("recording not found")

        with self._db_lock:
            row = self._db.execute(
                "SELECT cloud_object,synced_at_ms FROM media_sync WHERE local_path=?",
                (str(path),),
            ).fetchone()
        cloud_deleted = False
        if row and row[1] and self.client is not None:
            # Keep the local copy until the remote delete has succeeded.
            self.client.delete_object(row[0])
            cloud_deleted = True

        path.unlink()
        with self._db_lock:
            self._db.execute("DELETE FROM media_sync WHERE local_path=?", (str(path),))
            self._db.commit()
        if self.archive_store is not None:
            self.archive_store.record("media.deleted", {
                "file_name": filename, "cloud_deleted": cloud_deleted,
            })
        return {"deleted": True, "cloud_deleted": cloud_deleted, "file_name": filename}

    def _run(self):
        while not self._stop.wait(self.scan_interval_seconds):
            self.scan_once()

    def status(self):
        with self._db_lock:
            total = self._db.execute("SELECT COUNT(*) FROM media_sync").fetchone()[0]
            synced = self._db.execute(
                "SELECT COUNT(*) FROM media_sync WHERE synced_at_ms IS NOT NULL"
            ).fetchone()[0]
            pending = self._db.execute(
                "SELECT COUNT(*) FROM media_sync WHERE synced_at_ms IS NULL"
            ).fetchone()[0]
        with self._lock:
            return {
                "configured": self.client is not None,
                "worker_running": bool(self._thread and self._thread.is_alive()),
                "tracked_files": int(total), "uploaded_files": int(synced),
                "pending_files": int(pending), "last_upload_ms": self._last_upload_ms,
                "last_error": self._last_error,
            }

    def close(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)
        with self._db_lock:
            self._db.close()


def create_media_sync_worker(media_dir, database_path, env=None, archive_store=None,
                              transport=None):
    env = os.environ if env is None else env
    project_url = str(env.get("SUPABASE_URL") or "").strip()
    secret = str(env.get("SUPABASE_SECRET_KEY") or env.get("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
    bucket = str(env.get("VYRON_SUPABASE_MEDIA_BUCKET") or "").strip()
    if not project_url and not secret and not bucket:
        return MediaSyncWorker(media_dir, database_path, None, archive_store)
    if not project_url or not secret or not bucket:
        raise MediaSyncConfigError(
            "SUPABASE_URL, SUPABASE_SECRET_KEY and VYRON_SUPABASE_MEDIA_BUCKET are all required for media sync"
        )
    client = SupabaseStorageClient(project_url, secret, bucket, transport=transport)
    return MediaSyncWorker(media_dir, database_path, client, archive_store)
