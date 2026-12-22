"""Durable SQLite archive and optional Supabase Postgres sync."""
from __future__ import annotations
import base64, json, os, re, sqlite3, threading, time, urllib.error, urllib.parse, urllib.request, uuid
from pathlib import Path

class ArchiveConfigError(RuntimeError): pass
class ArchiveRemoteError(RuntimeError): pass

def _now_ms(): return int(time.time() * 1000)
def _iso(ms):
    return time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(ms/1000)) + ".%03dZ" % (ms%1000)

class ArchiveStore:
    """Thread-safe SQLite archive. Data is durable locally before cloud sync."""
    def __init__(self, path):
        self.path = Path(path).expanduser().resolve()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = threading.RLock()
        self.db = sqlite3.connect(str(self.path), timeout=15, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        with self.lock:
            self.db.execute("PRAGMA journal_mode=WAL")
            self.db.execute("PRAGMA synchronous=FULL")
            self.db.execute("PRAGMA busy_timeout=15000")
            self.db.executescript("""
              CREATE TABLE IF NOT EXISTS archive_records(
                record_id TEXT PRIMARY KEY, sequence INTEGER, record_type TEXT NOT NULL,
                recorded_at_ms INTEGER NOT NULL, payload_json TEXT NOT NULL,
                synced_at_ms INTEGER, sync_error TEXT);
              CREATE INDEX IF NOT EXISTS archive_type_time
                ON archive_records(record_type,recorded_at_ms DESC);
              CREATE INDEX IF NOT EXISTS archive_pending
                ON archive_records(synced_at_ms,recorded_at_ms);
              CREATE TABLE IF NOT EXISTS archive_deletions(
                record_id TEXT PRIMARY KEY, deleted_at_ms INTEGER NOT NULL);
            """)
            self.db.commit()

    def close(self):
        with self.lock: self.db.close()

    def record(self, record_type, payload, record_id=None, sequence=None, recorded_at_ms=None):
        kind = str(record_type).strip().lower()
        if not re.fullmatch(r"[a-z][a-z0-9_.-]{0,63}", kind) or not isinstance(payload, dict):
            raise ValueError("invalid archive record")
        identity = record_id or uuid.uuid4().hex
        if not identity or len(identity) > 180: raise ValueError("invalid record ID")
        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        with self.lock:
            self.db.execute(
              "INSERT OR IGNORE INTO archive_records(record_id,sequence,record_type,recorded_at_ms,payload_json) VALUES(?,?,?,?,?)",
              (identity, sequence, kind, int(recorded_at_ms or _now_ms()), raw))
            self.db.commit()
        return identity

    def list_records(self, record_type=None, since_ms=None, before_ms=None, search="", limit=100, offset=0):
        clauses, args = [], []
        if record_type: clauses.append("record_type=?"); args.append(str(record_type).lower())
        if since_ms is not None: clauses.append("recorded_at_ms>=?"); args.append(int(since_ms))
        if before_ms is not None: clauses.append("recorded_at_ms<?"); args.append(int(before_ms))
        if search: clauses.append("payload_json LIKE ?"); args.append("%"+str(search)[:120]+"%")
        where = (" WHERE "+" AND ".join(clauses)) if clauses else ""
        limit=max(1,min(int(limit),5000)); offset=max(0,min(int(offset),1000000))
        with self.lock:
            total=self.db.execute("SELECT COUNT(*) FROM archive_records"+where,args).fetchone()[0]  # nosec B608
            rows=self.db.execute(
              "SELECT * FROM archive_records"+where+  # nosec B608
              " ORDER BY recorded_at_ms DESC,rowid DESC LIMIT ? OFFSET ?",args+[limit,offset]).fetchall()
        records=[{
          "record_id":r["record_id"],"sequence":r["sequence"],"record_type":r["record_type"],
          "recorded_at_ms":r["recorded_at_ms"],"recorded_at":_iso(r["recorded_at_ms"]),
          "payload":json.loads(r["payload_json"]),"cloud_synced":r["synced_at_ms"] is not None,
          "sync_error":r["sync_error"] or ""
        } for r in rows]
        return {"records":records,"total":int(total),"limit":limit,"offset":offset}

    def unsynced(self, limit=100):
        with self.lock:
            rows=self.db.execute(
              "SELECT * FROM archive_records WHERE synced_at_ms IS NULL ORDER BY recorded_at_ms LIMIT ?",
              (max(1,min(int(limit),500)),)).fetchall()
        return [{"record_id":r["record_id"],"sequence":r["sequence"],
                 "record_type":r["record_type"],"recorded_at":_iso(r["recorded_at_ms"]),
                 "payload":json.loads(r["payload_json"])} for r in rows]

    def mark_synced(self, ids):
        with self.lock:
            self.db.executemany("UPDATE archive_records SET synced_at_ms=?,sync_error=NULL WHERE record_id=?",
                                [(_now_ms(),x) for x in ids]); self.db.commit()

    def mark_sync_error(self, ids, message):
        with self.lock:
            self.db.executemany("UPDATE archive_records SET sync_error=? WHERE record_id=?",
                                [(str(message)[:240],x) for x in ids]); self.db.commit()

    def delete(self, record_ids=None, before_ms=None):
        if (record_ids is None)==(before_ms is None): raise ValueError("provide exactly one delete scope")
        with self.lock:
            if record_ids is not None:
                ids=list(dict.fromkeys(str(x) for x in record_ids))[:5000]
                if not ids: return []
                marks=",".join("?" for _ in ids)
                rows=self.db.execute("SELECT record_id FROM archive_records WHERE record_id IN ("+marks+")",ids).fetchall()  # nosec B608
            else:
                rows=self.db.execute("SELECT record_id FROM archive_records WHERE recorded_at_ms<?",(int(before_ms),)).fetchall()
            ids=[r["record_id"] for r in rows]
            if ids:
                now=_now_ms()
                self.db.executemany("INSERT OR REPLACE INTO archive_deletions VALUES(?,?)",[(x,now) for x in ids])
                self.db.executemany("DELETE FROM archive_records WHERE record_id=?",[(x,) for x in ids])
                self.db.commit()
            return ids

    def pending_deletions(self, limit=100):
        with self.lock:
            rows=self.db.execute("SELECT record_id FROM archive_deletions ORDER BY deleted_at_ms LIMIT ?",
                                 (max(1,min(int(limit),500)),)).fetchall()
        return [r[0] for r in rows]

    def mark_deletions_synced(self, ids):
        with self.lock:
            self.db.executemany("DELETE FROM archive_deletions WHERE record_id=?",[(x,) for x in ids])
            self.db.commit()

    def stats(self):
        with self.lock:
            total=self.db.execute("SELECT COUNT(*) FROM archive_records").fetchone()[0]
            pending=self.db.execute("SELECT COUNT(*) FROM archive_records WHERE synced_at_ms IS NULL").fetchone()[0]
            deletes=self.db.execute("SELECT COUNT(*) FROM archive_deletions").fetchone()[0]
            oldest=self.db.execute("SELECT MIN(recorded_at_ms) FROM archive_records").fetchone()[0]
        return {"total_records":int(total),"unsynced_records":int(pending),
                "pending_cloud_deletions":int(deletes),"oldest_recorded_at_ms":oldest}

    def prune(self, retention_days, now_ms=None):
        """Delete records older than the retention window. Returns deleted IDs."""
        days = float(retention_days)
        if not (0 < days <= 36500):
            raise ValueError("retention_days must be within 0..36500")
        cutoff = int(now_ms if now_ms is not None else _now_ms()) - int(days * 86400 * 1000)
        return self.delete(before_ms=cutoff)

    def export_json(self, record_type=None, since_ms=None, before_ms=None):
        records=[]; offset=0
        while True:
            page=self.list_records(record_type,since_ms,before_ms,limit=1000,offset=offset)
            records.extend(page["records"]); offset+=len(page["records"])
            if offset>=page["total"] or not page["records"]: break
        return json.dumps({"schema_version":1,"exported_at":_iso(_now_ms()),
                           "count":len(records),"records":records},
                          ensure_ascii=False,indent=2,allow_nan=False).encode()

    def import_records(self, backup):
        """Restore records from an export_json backup. Idempotent by record_id.

        Imported records are left unsynced so cloud sync can upload them again.
        Invalid entries are rejected and reported; valid entries are restored.
        """
        records = parse_backup(backup)
        imported = skipped = 0
        errors = []
        with self.lock:
            try:
                for index, item in enumerate(records):
                    if not isinstance(item, dict):
                        errors.append("record %d is not an object" % index)
                        continue
                    rid = item.get("record_id")
                    kind = str(item.get("record_type") or "").strip().lower()
                    stamp = item.get("recorded_at_ms")
                    payload = item.get("payload")
                    sequence = item.get("sequence")
                    if (not isinstance(rid, str) or not rid or len(rid) > 180
                            or not re.fullmatch(r"[a-z][a-z0-9_.-]{0,63}", kind)
                            or not isinstance(stamp, int) or isinstance(stamp, bool) or stamp < 0
                            or not isinstance(payload, dict)
                            or (sequence is not None and
                                (not isinstance(sequence, int) or isinstance(sequence, bool)))):
                        errors.append("record %d is invalid" % index)
                        continue
                    try:
                        raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False)
                    except (TypeError, ValueError):
                        errors.append("record %d payload is not JSON-safe" % index)
                        continue
                    cursor = self.db.execute(
                        "INSERT OR IGNORE INTO archive_records"
                        "(record_id,sequence,record_type,recorded_at_ms,payload_json) VALUES(?,?,?,?,?)",
                        (rid, sequence, kind, stamp, raw))
                    if cursor.rowcount:
                        imported += 1
                    else:
                        skipped += 1
                self.db.commit()
            except BaseException:
                # A restore is all-or-nothing: an unexpected failure must not
                # leave a half-imported archive behind.
                self.db.rollback()
                raise
        return {"imported": imported, "skipped": skipped,
                "invalid": len(errors), "errors": errors[:20]}

def parse_backup(backup):
    """Validate a backup container and return its record list.

    Raises ValueError when the backup is not a valid schema_version 1 export.
    Per-record validation happens in ArchiveStore.import_records.
    """
    if isinstance(backup, (bytes, bytearray)):
        try:
            backup = json.loads(bytes(backup).decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise ValueError("backup is not valid UTF-8 JSON") from None
    if not isinstance(backup, dict):
        raise ValueError("backup must be a JSON object")
    version = backup.get("schema_version")
    if isinstance(version, bool) or version != 1:
        raise ValueError("unsupported backup schema_version")
    records = backup.get("records")
    if not isinstance(records, list):
        raise ValueError("backup records must be a list")
    if len(records) > 200000:
        raise ValueError("backup has more than 200000 records")
    return records


class SupabaseArchiveClient:
    """PostgREST client. Only service-role/secret keys are accepted."""
    def __init__(self, project_url, secret_key, table="vyron_records", transport=None):
        self.base_url=str(project_url or "").strip().rstrip("/")
        self.secret_key=str(secret_key or "").strip()
        if not self.base_url.startswith("https://"): raise ArchiveConfigError("SUPABASE_URL must use HTTPS")
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,62}",table): raise ArchiveConfigError("invalid table name")
        key=self.secret_key
        if key.startswith(("sb_publishable_","sb_anon_")): raise ArchiveConfigError("anon/publishable key cannot write archive")
        if key.startswith("eyJ"):
            try:
                part=key.split(".")[1]; raw=base64.urlsafe_b64decode(part+"="*(-len(part)%4))
                role=json.loads(raw.decode()).get("role")
            except Exception: role=None
            if role!="service_role": raise ArchiveConfigError("legacy key must have service_role claim")
        elif not key.startswith("sb_secret_"): raise ArchiveConfigError("use sb_secret_ or legacy service_role JWT")
        self.table=table; self.transport=transport or self._request

    def _headers(self):
        h={"apikey":self.secret_key}
        if self.secret_key.startswith("eyJ"): h["Authorization"]="Bearer "+self.secret_key
        return h

    def _request(self, method, url, payload=None):
        body=None if payload is None else json.dumps(payload,separators=(",",":")).encode()
        req=urllib.request.Request(url,data=body,headers={**self._headers(),
          "Content-Type":"application/json","Prefer":"resolution=merge-duplicates,return=minimal"},method=method)
        try:
            with urllib.request.urlopen(req,timeout=20) as response: raw=response.read()  # nosec B310
        except urllib.error.HTTPError as e: raise ArchiveRemoteError("Supabase returned HTTP %d"%e.code) from None
        except (urllib.error.URLError,TimeoutError,OSError) as e:
            raise ArchiveRemoteError("Supabase request failed: %s"%type(e).__name__) from None
        try: value=json.loads(raw.decode()) if raw else {}
        except ValueError: return {}
        return value if isinstance(value,dict) else {}

    def upsert(self, records):
        if not records:return
        payload=[{"record_id":r["record_id"],"sequence":r.get("sequence"),
          "record_type":r["record_type"],"recorded_at":r["recorded_at"],"payload":r["payload"]} for r in records]
        self.transport("POST",self.base_url+"/rest/v1/"+self.table+"?on_conflict=record_id",payload)

    def delete_ids(self, ids):
        for identity in ids:
            q=urllib.parse.urlencode({"record_id":"eq."+identity})
            self.transport("DELETE",self.base_url+"/rest/v1/"+self.table+"?"+q,None)


def create_cloud_client(env=None, transport=None):
    env=os.environ if env is None else env
    url=str(env.get("SUPABASE_URL") or "").strip()
    key=str(env.get("SUPABASE_SECRET_KEY") or env.get("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
    if not url and not key:return None
    if not url or not key:raise ArchiveConfigError("SUPABASE_URL and SUPABASE_SECRET_KEY are both required")
    return SupabaseArchiveClient(url,key,str(env.get("VYRON_SUPABASE_TABLE") or "vyron_records"),transport)


class ArchiveWorker:
    def __init__(self, store, cloud=None, telemetry_interval_s=5, sync_interval_s=2):
        self.store,self.cloud=store,cloud
        self.telemetry_interval_s=max(1,min(float(telemetry_interval_s),3600))
        self.sync_interval_s=max(.5,float(sync_interval_s))
        self.stop_event=threading.Event(); self.sampler=None; self.syncer=None
        self.session=uuid.uuid4().hex; self.last_sync_ms=0; self.last_error=""
        self.status_lock=threading.Lock()

    def start(self, hub):
        if self.sampler and self.sampler.is_alive():return
        self.stop_event.clear()
        self.sampler=threading.Thread(target=self._sample,args=(hub,),name="archive-sampler",daemon=True)
        self.sampler.start()
        if self.cloud:
            self.syncer=threading.Thread(target=self._sync,name="archive-cloud-sync",daemon=True)
            self.syncer.start()

    def _sample(self, hub):
        last_seq=0; last_telemetry=0.0
        while not self.stop_event.wait(.5):
            try:
                for event in hub.events(last_seq):
                    seq=int(event.get("seq") or 0)
                    self.store.record("event",event,"%s:event:%d"%(self.session,seq),seq)
                    last_seq=max(last_seq,seq)
                last_seq=max(last_seq,int(hub.seq))
                now=time.monotonic()
                if now-last_telemetry>=self.telemetry_interval_s:
                    self.store.record("telemetry",hub.snapshot(),
                        "%s:telemetry:%d"%(self.session,_now_ms()))
                    last_telemetry=now
            except Exception as e:
                with self.status_lock:self.last_error="archive sampler: "+type(e).__name__

    def sync_once(self):
        """Run one cloud sync pass. Returns True on success, False on failure.

        Local records and delete tombstones stay queued when the cloud fails,
        so the next pass retries them without data loss.
        """
        if self.cloud is None:
            return False
        rows=[]
        try:
            deletions=self.store.pending_deletions()
            if deletions:self.cloud.delete_ids(deletions); self.store.mark_deletions_synced(deletions)
            rows=self.store.unsynced()
            if rows:self.cloud.upsert(rows); self.store.mark_synced([x["record_id"] for x in rows])
            with self.status_lock:self.last_sync_ms=_now_ms(); self.last_error=""
            return True
        except Exception as e:
            if rows:self.store.mark_sync_error([x["record_id"] for x in rows],type(e).__name__)
            with self.status_lock:self.last_error="cloud sync: "+type(e).__name__
            return False

    def _sync(self):
        while not self.stop_event.wait(self.sync_interval_s):
            self.sync_once()

    def delete(self, record_ids=None, before_ms=None):
        return len(self.store.delete(record_ids=record_ids,before_ms=before_ms))

    def status(self):
        data=self.store.stats()
        with self.status_lock:
            data.update({"cloud_enabled":self.cloud is not None,
              "sync_worker_running":bool(self.syncer and self.syncer.is_alive()),
              "sampler_running":bool(self.sampler and self.sampler.is_alive()),
              "last_sync_ms":self.last_sync_ms,"last_error":self.last_error})
        return data

    def close(self):
        self.stop_event.set()
        for thread in (self.sampler,self.syncer):
            if thread:thread.join(timeout=3)
        self.store.close()
