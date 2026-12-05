import unittest, copy, datetime as dt
import radar_event_watch_shadow as m
class Tests(unittest.TestCase):
    def setUp(self):
        self.now="2026-12-03T03:00:00+00:00"
        self.row={"key":"a"*64,"origin":"public_feeds","feed_id":"bitcoin_quantum","title":"NSA urges immediate adoption of post-quantum cryptography","source":"test","url":"https://example.com/a","published_at":"2026-12-03T02:10:00Z","first_seen_at":"2026-12-03T02:36:00Z"}
        self.b={"schema":"ai-scan-hub-route-batch-v1","route_id":"global-viral-radar","source_only":True,"generated_at":"2026-12-03T02:55:00Z","opportunity_public_source_window":{"public_only":True,"version":1,"items":[self.row]}}
    def seal(self):self.b.pop("batch_sha256",None);self.b["batch_sha256"]=m.digest(self.b);return self.b
    def select(self):return m.select(self.seal(),self.now)
    def test_warning(self):self.assertEqual(self.select()[0]["phase"],"POLICY_WARNING")
    def test_counter(self):self.row["title"]="NSA says no immediate threat to cryptography";self.assertEqual(self.select()[0]["phase"],"COUNTERCLAIM")
    def test_generic_price(self):self.row["title"]="Bitcoin plunges on quantum fears";self.assertEqual(self.select(),[])
    def test_generic_quantum(self):self.row["title"]="Quantum computer breakthrough";self.assertEqual(self.select(),[])
    def test_private(self):self.row["origin"]="rss";self.assertEqual(self.select(),[])
    def test_bad_clock(self):self.row["published_at"]="2026-12-03T02:45:00Z";self.assertEqual(self.select(),[])
    def test_future(self):self.row["first_seen_at"]="2026-12-03T03:01:00Z";self.assertEqual(self.select(),[])
    def test_bad_url(self):self.row["url"]="file:///etc/passwd";self.assertEqual(self.select(),[])
    def test_stale(self):
        self.b["generated_at"]="2026-12-03T00:00:00Z"
        with self.assertRaisesRegex(ValueError,"BATCH_AGE"):self.select()
    def test_corrupt(self):
        self.seal();self.row["title"]="tamper"
        with self.assertRaisesRegex(ValueError,"BATCH_HASH"):m.select(self.b,self.now)
    def test_idempotent(self):
        c={"cross_radar_handoff":{"global_to_opportunity":{"G2O|old":{"symbol":"NVDA"}}}}
        p=m.project(c,self.select(),self.now)
        self.assertEqual(p,m.project(p,self.select(),self.now))
        self.assertEqual(p["cross_radar_handoff"]["global_to_opportunity"],c["cross_radar_handoff"]["global_to_opportunity"])
        self.assertNotIn(m.KEY,c["cross_radar_handoff"])
    def test_replay_isolation(self):
        p=m.project({"cross_radar_handoff":{}},self.select(),self.now,replay=True,replay_cutoff=self.now)
        with self.assertRaisesRegex(ValueError,"REPLAY_LIVE_MIX_OR_SCHEMA"):m.project(p,self.select(),self.now)
    def test_replay_cutoff(self):
        self.assertEqual(m.select(self.seal(),self.now,replay_cutoff="2026-12-03T02:35:59Z"),[])
    def test_new_phase(self):
        p=m.project({"cross_radar_handoff":{}},self.select(),self.now)
        self.row["key"]="b"*64;self.row["title"]="NSA says no immediate threat to cryptography"
        p=m.project(p,self.select(),self.now)
        f=p["cross_radar_handoff"][m.KEY]["families"][m.FAMILY]
        self.assertEqual(len(f["episodes"][f["active"]]["rows"]),2)
        self.assertEqual(f["episodes"][f["active"]]["state"],"EVENT_WATCH_RESEARCH_ONLY")
    def family(self,p):return p["cross_radar_handoff"][m.KEY]["families"][m.FAMILY]
    def late(self):
        self.now="2026-12-04T03:00:00+00:00"
        self.b["generated_at"]="2026-12-04T02:55:00Z"
        self.row.update(key="b"*64,published_at="2026-12-04T02:10:00Z",first_seen_at="2026-12-04T02:36:00Z")
    def test_expiry_without_new_rows(self):
        p=m.project({"cross_radar_handoff":{}},self.select(),self.now)
        p=m.project(p,[],"2026-12-04T02:36:00Z")
        f=self.family(p)
        self.assertIsNone(f["active"])
        self.assertEqual(next(iter(f["episodes"].values()))["state"],"EXPIRED_REVIEW_ONLY")
    def test_no_extension(self):
        p=m.project({"cross_radar_handoff":{}},self.select(),self.now)
        self.row.update(key="b"*64,first_seen_at="2026-12-03T02:45:00Z")
        p=m.project(p,self.select(),self.now)
        e=next(iter(self.family(p)["episodes"].values()))
        self.assertEqual(e["expires_at"],"2026-12-04T02:36:00+00:00")
    def test_late_pending_not_reopen(self):
        p=m.project({"cross_radar_handoff":{}},self.select(),self.now)
        self.late()
        p=m.project(p,self.select(),self.now)
        f=self.family(p)
        self.assertIsNone(f["active"])
        self.assertEqual(len(f["episodes"]),1)
        self.assertIn("b"*64,f["pending"])
        self.assertEqual(p,m.project(p,self.select(),self.now))
    def test_owner_reopen(self):
        p=m.project({"cross_radar_handoff":{}},self.select(),self.now)
        self.late();p=m.project(p,self.select(),self.now)
        review={"material_new_event":True,"source_key":"b"*64,"evidence_ref":"owner-review:test"}
        p=m.propose_reopen(p,m.FAMILY,"b"*64,"OWNER:second_event",review,self.now)
        f=self.family(p)
        self.assertEqual(len(f["episodes"]),2)
        self.assertEqual(f["active"],"OWNER:second_event")
        self.assertEqual(f["episodes"][f["active"]]["signal_state"],"NOT_AUTHORIZED")
    def test_no_unreviewed_reopen(self):
        p=m.project({"cross_radar_handoff":{}},self.select(),self.now)
        self.late();p=m.project(p,self.select(),self.now)
        with self.assertRaisesRegex(ValueError,"REOPEN_EVIDENCE_REQUIRED"):
            m.propose_reopen(p,m.FAMILY,"b"*64,"OWNER:second_event",{},self.now)
    def test_oil(self):
        self.row.update(feed_id="geopolitics",title="Iran claims tankers hit sea mines in Strait of Hormuz")
        r=self.select()[0]
        self.assertEqual(r["asset"],"CRUDE_OIL")
        self.assertEqual(r["mapping_status"],"HYPOTHESIS_NEEDS_OWNER_REVIEW")
    def test_hormuz_non_oil(self):
        self.row.update(feed_id="P0",title="F-16 goes down over Strait of Hormuz")
        self.assertEqual(self.select(),[])
    def test_old_publication(self):
        self.row["published_at"]="2026-12-01T02:10:00Z"
        self.assertEqual(self.select(),[])
    def test_regression(self):
        p=m.project({"cross_radar_handoff":{}},self.select(),self.now)
        with self.assertRaisesRegex(ValueError,"CLOCK_REGRESSION"):
            m.project(p,[],"2026-12-03T02:59:00Z")
    def test_replay_explicit_clock(self):
        with self.assertRaisesRegex(ValueError,"REPLAY_CLOCK_REQUIRED"):
            m.project({"cross_radar_handoff":{}},self.select(),self.now,replay=True)
    def test_replay_expiry_uses_cutoff(self):
        p=m.project({"cross_radar_handoff":{}},self.select(),"2026-12-05T03:00:00Z",replay=True,replay_cutoff=self.now)
        self.assertIsNotNone(self.family(p)["active"])
    def test_legacy_rejected(self):
        with self.assertRaisesRegex(ValueError,"LEGACY_SHADOW_REVIEW_REQUIRED"):
            m.project({"cross_radar_handoff":{"event_reaction_shadow_v1":{}}},self.select(),self.now)
    def test_exact_expiry_cutoff(self):
        self.row["published_at"]="2026-12-02T03:00:00Z"
        self.assertEqual(self.select(),[])
    def test_project_exact_expiry(self):
        rows=self.select()
        p=m.project({"cross_radar_handoff":{}},rows,"2026-12-04T02:10:00Z")
        self.assertFalse(any(f["active"] for f in p["cross_radar_handoff"][m.KEY]["families"].values()))
if __name__=="__main__":unittest.main()
