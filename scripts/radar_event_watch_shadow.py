"""ORV3 research-only early event watch projector (candidate, not deployed).
Uses existing Global public batch; no network, writes, orders or notification.
A narrowly scoped BTC cryptography pilot. Matching is routing, not fact checking.
"""
import copy
import datetime as dt
import hashlib
import json
import re
from urllib.parse import urlparse

SCHEMA = "orv3-event-watch-shadow-v1"
FAMILY = "BTC_CRYPTOGRAPHY_POLICY_WARNING"
SOURCE_FEEDS = {"bitcoin_quantum", "AI", "markets_crypto"}
UTC = dt.timezone.utc

def stamp(s):
    v = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    if v.tzinfo is None:
        raise ValueError("NAIVE_TIME")
    return v.astimezone(UTC)

def digest(d):
    return hashlib.sha256(json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()

def select(batch, as_of, *, replay_cutoff=None):
    raw = dict(batch)
    checksum = raw.pop("batch_sha256", None)
    if not isinstance(checksum, str) or digest(raw) != checksum:
        raise ValueError("BATCH_HASH")
    if raw.get("schema") != "ai-scan-hub-route-batch-v1" or raw.get("route_id") != "global-viral-radar" or raw.get("source_only") is not True:
        raise ValueError("BATCH_OWNER")
    generated = stamp(raw["generated_at"])
    now = stamp(as_of)
    age = (now - generated).total_seconds()
    if not 0 <= age <= 5400:
        raise ValueError("BATCH_AGE")
    # Replay is a retrospective view of retained rows, NOT a historical source snapshot.
    cutoff = stamp(replay_cutoff) if replay_cutoff else now
    if cutoff > now or (now - cutoff).total_seconds() > 96 * 3600:
        raise ValueError("REPLAY_WINDOW")
    window = raw["opportunity_public_source_window"]
    if window.get("public_only") is not True or window.get("version") != 1:
        raise ValueError("PUBLIC_WINDOW")
    items = window["items"]
    if len(items) > 4000:
        raise ValueError("WINDOW_CAP")
    result = []
    for r in items:
        if r.get("origin") != "public_feeds" or r.get("feed_id") not in SOURCE_FEEDS:
            continue
        try:
            pub, first = stamp(r["published_at"]), stamp(r["first_seen_at"])
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        if not pub <= first <= min(cutoff, generated):
            continue
        if (cutoff - first).total_seconds() > 24 * 3600:
            continue
        k = r.get("key", "")
        if not re.fullmatch(r"[a-f0-9]{64}", k):
            continue
        url = urlparse(r.get("url") or "")
        if url.scheme != "https" or not url.hostname or url.username or url.password:
            continue
        title = r.get("title", "")
        # Named policy authority AND an explicit cryptography action; no price-only or generic quantum headline.
        if not re.search(r"\bNSA\b|\bCISA\b|national security agency", title, re.I):
            continue
        if not re.search(r"cryptograph|post.quantum|quantum.safe", title, re.I):
            continue
        if not re.search(r"\burg(?:e[sd]?|ing|ent|ency)\b|\bwarn(?:s|ed|ing)?\b|\bspeed(?:s|ing)? up\b|\bimmediate\b|\bfaster\b|\baccelerat", title, re.I):
            continue
        # Classify explicit counterclaims separately; ambiguous mixed headlines require a human.
        phase = "COUNTERCLAIM" if re.search(r"not (?:an? )?(?:immediate|new)|isn.t an immediate|no (?:immediate|practical|new)", title, re.I) else "POLICY_WARNING"
        result.append({"source_key": k, "family": FAMILY, "asset": "BTC", "phase": phase,
                       "first_seen_at": first.isoformat(), "published_at": pub.isoformat(),
                       "title": title[:500], "source": str(r.get("source",""))[:160], "url": r["url"],
                       "source_batch_sha": checksum, "claim_status": "UNVERIFIED_DISCOVERY",
                       "price_status": "NOT_EVALUATED", "signal_state": "NOT_AUTHORIZED"})
    return sorted(result, key=lambda x: (x["first_seen_at"], x["source_key"]))

def project(checkpoint, rows, observed_at, *, replay=False):
    """Pure projection into existing cross_radar_handoff; caller owns CAS.
    Source records dedup by exact key. Related headlines group into one family.
    No immutable source record is overwritten; no trade/lifecycle promotion.
    """
    now = stamp(observed_at)
    out = copy.deepcopy(checkpoint)
    h = out["cross_radar_handoff"]
    state = h.setdefault("event_reaction_shadow_v1", {"schema": SCHEMA, "families": {}})
    if state.get("schema") != SCHEMA:
        raise ValueError("STATE_SCHEMA")
    for r in rows:
        if r["family"] != FAMILY or r["asset"] != "BTC" or r["signal_state"] != "NOT_AUTHORIZED" or r["claim_status"] != "UNVERIFIED_DISCOVERY":
            raise ValueError("ROW_SCOPE")
        if stamp(r["first_seen_at"]) > now:
            raise ValueError("FUTURE_ROW")
        f = state["families"].setdefault(FAMILY, {"asset": "BTC", "state": "EVENT_WATCH_RESEARCH_ONLY",
                         "signal_state": "NOT_AUTHORIZED", "rows": {},
                         "first_seen_at": r["first_seen_at"], "first_projected_at": now.isoformat(),
                         "retrospective": bool(replay)})
        if f["retrospective"] != bool(replay):
            raise ValueError("REPLAY_LIVE_MIX")
        prior = f["rows"].get(r["source_key"])
        if prior is not None:
            continue
        if len(f["rows"]) >= 128:
            raise ValueError("FAMILY_CAP_REVIEW_REQUIRED")
        f["rows"][r["source_key"]] = copy.deepcopy(r)
        f["first_seen_at"] = min(f["first_seen_at"], r["first_seen_at"])
    return out
