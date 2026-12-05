"""Isolated QA: no real Dropbox, provider, or production mutation."""
import contextlib, copy, datetime as dt, json, pathlib, tempfile, unittest
import radar_handoff_runtime as r
import radar_event_watch_shadow as m
class Fake:
    def __init__(self, raw):
        self.raw=raw; self.rev="r1"; self.writes=0; self.reads=0; self.mode="ok"
    @contextlib.contextmanager
    def path_lock(self,path):
        assert path==r.CHECKPOINT
        yield
    def download_text(self,path):
        assert path==r.CHECKPOINT
        self.reads+=1
        return self.raw,{"rev":self.rev}
    def upload_text(self,path,text,expected_rev):
        assert path==r.CHECKPOINT and expected_rev==self.rev
        self.writes+=1
        if self.mode=="failed": raise RuntimeError("rejected")
        if self.mode=="conflict":
            self.raw=json.dumps({"concurrent":True}); self.rev="r-other"
            raise RuntimeError("conflict")
        self.raw=text; self.rev="r2"
        if self.mode=="lost": raise TimeoutError("lost response")
        if self.mode=="mismatch": self.raw+=" "
        return {"rev":self.rev}
class Test(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.p=pathlib.Path(self.temp.name)/"engine.json"
        self.old={"cross_radar_handoff":{"schema":"global-opportunity-handoff-v1","global_to_opportunity":{"G2O|old":{"symbol":"NVDA"}},"opportunity_to_global":{"O2G|old":{"source":"test"}}},"protected":{"value":123}}
        self.raw=json.dumps(self.old)+"\n";self.p.write_text(self.raw)
        self.s=Fake(self.raw)
        self.now="2026-12-03T03:00:00+00:00"
        self.row={"key":"a"*64,"origin":"public_feeds","feed_id":"bitcoin_quantum","title":"NSA urges immediate adoption of post-quantum cryptography","source":"test","url":"https://example.com/a","published_at":"2026-12-03T02:10:00Z","first_seen_at":"2026-12-03T02:36:00Z"}
        self.b={"schema":"ai-scan-hub-route-batch-v1","route_id":"global-viral-radar","source_only":True,"generated_at":"2026-12-03T02:55:00Z","opportunity_public_source_window":{"public_only":True,"version":1,"items":[self.row]}}
    def seal(self):
        self.b.pop("batch_sha256",None);self.b["batch_sha256"]=m.digest(self.b)
    def run_tx(self,commit=False):
        self.seal();return r.event_watch_transaction(self.s,self.b,self.p,now_fn=lambda:self.now,commit=commit)
    def test_preview(self):
        a=self.run_tx();self.assertEqual(a["status"],"PREVIEW_ONLY");self.assertEqual(self.s.writes,0);self.assertEqual(self.p.read_text(),self.raw)
    def test_no_candidates_no_empty_write(self):
        self.b["opportunity_public_source_window"]["items"]=[]
        self.assertEqual(self.run_tx(True)["status"],"NO_CHANGE_VERIFIED");self.assertEqual(self.s.writes,0)
    def test_commit_and_noop(self):
        a=self.run_tx(True)
        self.assertTrue(a["persisted"]);self.assertEqual(a["intake_latency_seconds"],[1440]);self.assertEqual(self.s.raw,self.p.read_text())
        p=json.loads(self.s.raw);p["cross_radar_handoff"].pop(m.KEY)
        self.assertEqual(p,self.old)
        self.assertEqual(self.run_tx(True)["status"],"NO_CHANGE_VERIFIED");self.assertEqual(self.s.writes,1)
    def test_stale(self):
        self.now="2026-12-03T05:00:00+00:00"
        with self.assertRaisesRegex(ValueError,"BATCH_AGE"):self.run_tx(True)
        self.assertEqual(self.s.reads,0)
    def test_corrupt(self):
        self.seal();self.row["title"]="tamper"
        with self.assertRaisesRegex(ValueError,"BATCH_HASH"):r.event_watch_transaction(self.s,self.b,self.p,now_fn=lambda:self.now,commit=True)
        self.assertEqual(self.s.writes,0)
    def test_parity(self):
        self.p.write_text("{}")
        with self.assertRaisesRegex(RuntimeError,"PARITY"):self.run_tx(True)
        self.assertEqual(self.s.writes,0)
    def test_failed_rollback(self):
        self.s.mode="failed"
        with self.assertRaisesRegex(RuntimeError,"ROLLED_BACK"):self.run_tx(True)
        self.assertEqual(self.p.read_text(),self.raw)
        self.assertEqual(self.s.writes,1)
    def test_lost_response_readback(self):
        self.s.mode="lost"
        a=self.run_tx(True);self.assertTrue(a["persisted"]);self.assertTrue(a["upload_response_uncertain"]);self.assertEqual(self.s.writes,1)
    def test_cas_conflict(self):
        self.s.mode="conflict"
        with self.assertRaisesRegex(RuntimeError,"RECONCILIATION_REQUIRED"):self.run_tx(True)
        self.assertEqual(self.s.writes,1)
        self.assertEqual(json.loads(self.s.raw),{"concurrent":True})
    def test_readback_mismatch(self):
        self.s.mode="mismatch"
        with self.assertRaisesRegex(RuntimeError,"RECONCILIATION_REQUIRED"):self.run_tx(True)
        self.assertEqual(self.s.writes,1)
    def test_owner_requires_exact_batch(self):
        from unittest.mock import patch
        self.seal()
        with patch.object(r,"EVENT_BATCH",str(self.p)):
            self.p.write_text(json.dumps(self.b))
            with self.assertRaisesRegex(ValueError,"EXPECTED_BATCH_REQUIRED"):
                r.run_event_watch_shadow(commit=True)
            with self.assertRaisesRegex(ValueError,"EVENT_BATCH_CHANGED"):
                r.run_event_watch_shadow(commit=True,expected_batch_sha="0"*64)
if __name__=="__main__":unittest.main()
