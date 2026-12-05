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
        self.assertNotIn("event_reaction_shadow_v1",c["cross_radar_handoff"])
    def test_replay_isolation(self):
        p=m.project({"cross_radar_handoff":{}},self.select(),self.now,replay=True)
        with self.assertRaisesRegex(ValueError,"REPLAY_LIVE_MIX"):m.project(p,self.select(),self.now)
    def test_replay_cutoff(self):
        self.assertEqual(m.select(self.seal(),self.now,replay_cutoff="2026-12-03T02:35:59Z"),[])
    def test_new_phase(self):
        p=m.project({"cross_radar_handoff":{}},self.select(),self.now)
        self.row["key"]="b"*64;self.row["title"]="NSA says no immediate threat to cryptography"
        p=m.project(p,self.select(),self.now)
        f=p["cross_radar_handoff"]["event_reaction_shadow_v1"]["families"][m.FAMILY]
        self.assertEqual(len(f["rows"]),2)
        self.assertEqual(f["state"],"EVENT_WATCH_RESEARCH_ONLY")
if __name__=="__main__":unittest.main()
