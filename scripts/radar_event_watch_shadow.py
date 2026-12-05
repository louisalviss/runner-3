"""Research-only event watch candidate, not deployed.
Pure projection from the existing public GVR batch. No network, writes, trade,
notification, scheduling or authenticated owner decisions. Mapping is a hypothesis.
"""
import copy
import datetime as dt
import hashlib
import json
import re
from urllib.parse import urlparse

SCHEMA = "orv3-event-watch-shadow-v2"
KEY = "event_reaction_shadow_v2"
FAMILY = "BTC_CRYPTOGRAPHY_POLICY_WARNING"
OIL_FAMILY = "HORMUZ_OIL_SHIPPING_DISRUPTION"
ASSETS = {FAMILY: "BTC", OIL_FAMILY: "CRUDE_OIL"}
UTC = dt.timezone.utc
TTL = dt.timedelta(hours=24)
CAP = 128

def stamp(s):
    v = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    if v.tzinfo is None:
        raise ValueError("NAIVE_TIME")
    return v.astimezone(UTC)

def digest(d):
    return hashlib.sha256(json.dumps(d, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()

def route(feed, title):
    if (feed in {"bitcoin_quantum", "AI", "markets_crypto"}
        and re.search(r"\bNSA\b|\bCISA\b|national security agency", title, re.I)
        and re.search(r"cryptograph|post.quantum|quantum.safe", title, re.I)
        and re.search(r"\burg(?:e[sd]?|ing|ent|ency)\b|\bwarn(?:s|ed|ing)?\b|\bspeed(?:s|ing)? up\b|\bimmediate\b|\bfaster\b|\baccelerat", title, re.I)):
        counter = re.search(r"not (?:an? )?(?:immediate|new)|isn.t an immediate|no (?:immediate|practical|new)", title, re.I)
        return FAMILY, "COUNTERCLAIM" if counter else "POLICY_WARNING"
    if (feed in {"P0", "geopolitics"}
        and re.search(r"\bHormuz\b", title, re.I)
        and re.search(r"\btankers?\b|oil (?:shipments|exports|shipping|supplies)", title, re.I)
        and re.search(r"sea mines?|\bmined\b|\battack(?:s|ed)?\b|\bblock(?:s|ed|ade|ing)?\b|\bdisrupt(?:s|ed|ion)?\b|\bclos(?:e[sd]?|ure)\b", title, re.I)):
        return OIL_FAMILY, "SHIPPING_DISRUPTION_CLAIM"
    return None

def select(batch, as_of, *, replay_cutoff=None):
    raw = dict(batch)
    checksum = raw.pop("batch_sha256", None)
    if not isinstance(checksum, str) or digest(raw) != checksum:
        raise ValueError("BATCH_HASH")
    if raw.get("schema") != "ai-scan-hub-route-batch-v1" or raw.get("route_id") != "global-viral-radar" or raw.get("source_only") is not True:
        raise ValueError("BATCH_OWNER")
    generated, now = stamp(raw["generated_at"]), stamp(as_of)
    if not 0 <= (now - generated).total_seconds() <= 5400:
        raise ValueError("BATCH_AGE")
    # Retained-window replay is retrospective, never a historical capture claim.
    cutoff = stamp(replay_cutoff) if replay_cutoff else now
    if cutoff > now or now - cutoff > dt.timedelta(hours=96):
        raise ValueError("REPLAY_WINDOW")
    window = raw["opportunity_public_source_window"]
    if window.get("public_only") is not True or window.get("version") != 1:
        raise ValueError("PUBLIC_WINDOW")
    items = window["items"]
    if not isinstance(items, list) or len(items) > 4000:
        raise ValueError("WINDOW_CAP")
    result = []
    for r in items:
        if not isinstance(r, dict) or r.get("origin") != "public_feeds":
            continue
        try:
            pub, first = stamp(r["published_at"]), stamp(r["first_seen_at"])
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
        if not pub <= first <= min(cutoff, generated):
            continue
        if cutoff - pub >= TTL or cutoff - first >= TTL:
            continue
        k, title = r.get("key"), r.get("title")
        if not isinstance(k, str) or not re.fullmatch(r"[a-f0-9]{64}", k) or not isinstance(title, str):
            continue
        try:
            url = urlparse(r.get("url") or "")
            if url.scheme != "https" or not url.hostname or url.username or url.password:
                continue
        except (ValueError, TypeError, AttributeError):
            continue
        match = route(r.get("feed_id"), title)
        if not match:
            continue
        family, phase = match
        result.append({"source_key": k, "family": family, "asset": ASSETS[family], "phase": phase,
                       "first_seen_at": first.isoformat(), "published_at": pub.isoformat(),
                       "title": title[:500], "source": str(r.get("source", ""))[:160], "url": r["url"],
                       "source_batch_sha": checksum, "mapping_status": "HYPOTHESIS_NEEDS_OWNER_REVIEW",
                       "claim_status": "UNVERIFIED_DISCOVERY", "price_status": "NOT_EVALUATED",
                       "signal_state": "NOT_AUTHORIZED"})
    return sorted(result, key=lambda x: (x["first_seen_at"], x["source_key"]))

def empty_family(family):
    return {"asset": ASSETS[family], "active": None, "episodes": {}, "pending": {},
            "signal_state": "NOT_AUTHORIZED"}

def start_episode(f, row, clock, event_id, review=None):
    if event_id in f["episodes"] or len(f["episodes"]) >= 32:
        raise ValueError("EPISODE_ID_OR_CAP")
    first = stamp(row["first_seen_at"])
    f["episodes"][event_id] = {"state": "EVENT_WATCH_RESEARCH_ONLY", "signal_state": "NOT_AUTHORIZED",
        "first_seen_at": first.isoformat(), "expires_at": (first + TTL).isoformat(),
        "opened_at": clock.isoformat(), "rows": {row["source_key"]: copy.deepcopy(row)},
        "owner_review": copy.deepcopy(review), "phase_first_seen": {row["phase"]: row["first_seen_at"]}}
    f["active"] = event_id

def expire(f, clock):
    active = f["active"]
    if active and stamp(f["episodes"][active]["expires_at"]) <= clock:
        f["episodes"][active]["state"] = "EXPIRED_REVIEW_ONLY"
        f["active"] = None

def state_of(checkpoint, replay):
    h = checkpoint["cross_radar_handoff"]
    if "event_reaction_shadow_v1" in h:
        raise ValueError("LEGACY_SHADOW_REVIEW_REQUIRED")
    s = h.setdefault(KEY, {"schema": SCHEMA, "retrospective": bool(replay), "families": {}})
    if s.get("schema") != SCHEMA or s.get("retrospective") != bool(replay):
        raise ValueError("REPLAY_LIVE_MIX_OR_SCHEMA")
    return s

def validate_row(r, clock):
    if (r.get("family") not in ASSETS or r.get("asset") != ASSETS[r["family"]]
        or r.get("signal_state") != "NOT_AUTHORIZED" or r.get("claim_status") != "UNVERIFIED_DISCOVERY"
        or r.get("mapping_status") != "HYPOTHESIS_NEEDS_OWNER_REVIEW"
        or r.get("price_status") != "NOT_EVALUATED"
        or not re.fullmatch(r"[a-f0-9]{64}", r.get("source_key", ""))
        or not re.fullmatch(r"[a-f0-9]{64}", r.get("source_batch_sha", ""))):
        raise ValueError("ROW_SCOPE")
    if not stamp(r["published_at"]) <= stamp(r["first_seen_at"]) <= clock:
        raise ValueError("ROW_TIME")

def project(checkpoint, rows, observed_at, *, replay=False, replay_cutoff=None):
    """Pure state projection. Owner must CAS-write; replay must never persist live.
    24h expiry is a proposed review horizon, not a trading threshold.
    Repeated reports cannot extend expiry or automatically reopen a family.
    """
    now = stamp(observed_at)
    if bool(replay) != bool(replay_cutoff):
        raise ValueError("REPLAY_CLOCK_REQUIRED")
    clock = stamp(replay_cutoff) if replay else now
    if clock > now or now - clock > dt.timedelta(hours=96):
        raise ValueError("REPLAY_WINDOW")
    out = copy.deepcopy(checkpoint)
    s = state_of(out, replay)
    if s.get("last_clock") and clock < stamp(s["last_clock"]):
        raise ValueError("CLOCK_REGRESSION")
    for f in s["families"].values():
        expire(f, clock)
    changed = False
    for r in sorted(rows, key=lambda x: (stamp(x["first_seen_at"]), x["source_key"])):
        validate_row(r, clock)
        family = r["family"]
        f = s["families"].setdefault(family, empty_family(family))
        k = r["source_key"]
        # All prior source identities remain immutable, including expired and pending.
        if k in f["pending"] or any(k in e["rows"] for e in f["episodes"].values()):
            continue
        if clock - stamp(r["published_at"]) >= TTL:
            continue
        if not f["episodes"]:
            start_episode(f, r, clock, "DISCOVERY:" + k[:24])
        elif f["active"]:
            e = f["episodes"][f["active"]]
            if len(e["rows"]) >= CAP:
                raise ValueError("EPISODE_CAP_REVIEW_REQUIRED")
            e["rows"][k] = copy.deepcopy(r)
            e["phase_first_seen"][r["phase"]] = min(e["phase_first_seen"].get(r["phase"], r["first_seen_at"]), r["first_seen_at"])
            first = min(stamp(e["first_seen_at"]), stamp(r["first_seen_at"]))
            e["first_seen_at"], e["expires_at"] = first.isoformat(), (first + TTL).isoformat()
            expire(f, clock)
        else:
            if len(f["pending"]) >= CAP:
                raise ValueError("PENDING_CAP_REVIEW_REQUIRED")
            f["pending"][k] = copy.deepcopy(r)
        changed = True
    # last_clock is a projection clock, not source time or delivery receipt.
    if changed or out != checkpoint:
        s["last_clock"] = clock.isoformat()
    return out

def propose_reopen(checkpoint, family, source_key, event_id, owner_review, observed_at):
    """Pure owner-review proposal, NOT authentication or permission to write.
    Existing owner must independently verify a new material event, identity and source.
    No reopening from a repeated headline or an unauthenticated model classification.
    """
    now = stamp(observed_at)
    out = copy.deepcopy(checkpoint)
    s = state_of(out, False)
    f = s["families"][family]
    if s.get("last_clock") and now < stamp(s["last_clock"]):
        raise ValueError("CLOCK_REGRESSION")
    expire(f, now)
    if f["active"] or source_key not in f["pending"]:
        raise ValueError("REOPEN_NOT_PENDING")
    if (not isinstance(event_id, str) or not re.fullmatch(r"OWNER:[A-Za-z0-9_.-]{8,100}", event_id)
        or not isinstance(owner_review, dict) or owner_review.get("material_new_event") is not True
        or owner_review.get("source_key") != source_key
        or not isinstance(owner_review.get("evidence_ref"), str) or not owner_review["evidence_ref"].strip()):
        raise ValueError("REOPEN_EVIDENCE_REQUIRED")
    row = f["pending"][source_key]
    if now - stamp(row["first_seen_at"]) >= TTL or now - stamp(row["published_at"]) >= TTL:
        raise ValueError("REOPEN_SOURCE_STALE")
    start_episode(f, row, now, event_id, owner_review)
    del f["pending"][source_key]
    s["last_clock"] = now.isoformat()
    return out
