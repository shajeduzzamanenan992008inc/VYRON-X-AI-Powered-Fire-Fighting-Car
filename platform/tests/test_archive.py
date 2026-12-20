import json, tempfile, threading, time, unittest
from pathlib import Path
from vyron.archive import ArchiveConfigError, ArchiveStore, ArchiveWorker, SupabaseArchiveClient, create_cloud_client
from vyron.device import SimulatedDevice
from vyron.hub import Hub

class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.path=Path(self.temp.name)/"archive.db"
        self.store=ArchiveStore(self.path)
    def tearDown(self):
        self.store.close(); self.temp.cleanup()
    def test_data_survives_restart(self):
        rid=self.store.record("event",{"detail":"flame"},sequence=1)
        self.store.close(); other=ArchiveStore(self.path)
        try:self.assertEqual(other.list_records()["records"][0]["record_id"],rid)
        finally:other.close()
    def test_filter_search_and_bounds(self):
        self.store.record("event",{"detail":"gas"},recorded_at_ms=1000)
        self.store.record("telemetry",{"battery_v":12.1},recorded_at_ms=2000)
        self.store.record("event",{"detail":"fire"},recorded_at_ms=3000)
        page=self.store.list_records(record_type="event",search="fire",limit=99999)
        self.assertEqual(page["total"],1); self.assertEqual(page["limit"],5000)
        self.assertEqual(self.store.list_records(since_ms=2000)["total"],2)
    def test_delete_queues_remote_tombstone(self):
        rid=self.store.record("event",{"a":1})
        self.assertEqual(self.store.delete(record_ids=[rid]),[rid])
        self.assertEqual(self.store.pending_deletions(),[rid])
        self.store.mark_deletions_synced([rid]); self.assertEqual(self.store.pending_deletions(),[])
    def test_delete_requires_one_scope(self):
        with self.assertRaises(ValueError):self.store.delete()
        with self.assertRaises(ValueError):self.store.delete(record_ids=["x"],before_ms=10)
    def test_json_export(self):
        self.store.record("telemetry",{"v":12})
        self.assertEqual(json.loads(self.store.export_json())["count"],1)

class CloudArchiveTests(unittest.TestCase):
    def test_only_secure_service_keys_allowed(self):
        with self.assertRaises(ArchiveConfigError):SupabaseArchiveClient("http://bad","sb_secret_x")
        with self.assertRaises(ArchiveConfigError):SupabaseArchiveClient("https://x.supabase.co","sb_publishable_x")
        self.assertIsNone(create_cloud_client({}))
        with self.assertRaises(ArchiveConfigError):create_cloud_client({"SUPABASE_URL":"https://x.supabase.co"})
    def test_postgrest_upsert(self):
        calls=[]
        client=SupabaseArchiveClient("https://x.supabase.co","sb_secret_test",
          transport=lambda *args:calls.append(args) or {})
        client.upsert([{"record_id":"session:event:1","sequence":1,"record_type":"event",
          "recorded_at":"2026-12-14T10:00:00.000Z","payload":{"fire":True}}])
        self.assertEqual(calls[0][0],"POST"); self.assertIn("on_conflict=record_id",calls[0][1])
    def test_worker_samples_and_syncs(self):
        sent=[]
        cloud=SupabaseArchiveClient("https://x.supabase.co","sb_secret_test",
          transport=lambda *args:sent.append(args) or {})
        device=SimulatedDevice(); device.connect(); hub=Hub(device)
        with tempfile.TemporaryDirectory() as temp:
            store=ArchiveStore(Path(temp)/"db.sqlite")
            worker=ArchiveWorker(store,cloud,telemetry_interval_s=1,sync_interval_s=.5)
            worker.start(hub); hub._record("sensor.test","test event",True)
            deadline=time.monotonic()+2
            while time.monotonic()<deadline and not sent:time.sleep(.03)
            worker.close()
            self.assertTrue(sent); self.assertEqual(sent[0][0],"POST")
        device.close()

if __name__=="__main__":unittest.main()
