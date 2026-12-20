"""Phase 2.2: Weighted priority scoring, hazard lexicon, OSM location risk, and Min-Heap queue."""
import heapq
import math
import threading
from datetime import datetime
from typing import Dict, List, Optional, Tuple

HIGH_HAZARD_PHRASES = (
    "live wire",
    "snapped",
    "snapped wire",
    "exposed wire",
    "high voltage",
    "sparking",
    "fire",
    "blast",
    "explosion",
    "open manhole",
    "accident",
    "accidents",
    "burst",
    "collapsed",
    "collapse",
    "overflow",
    "overflowing",
    "sinkhole",
    "flooding",
    "electrocution",
    "toxic",
    "fatal",
)

MEDIUM_HAZARD_PHRASES = (
    "pothole",
    "potholes",
    "leak",
    "leaking",
    "leakage",
    "clogged",
    "choked",
    "blocked",
    "broken",
    "outage",
    "blackout",
    "no water",
    "contaminated",
    "rotting",
    "stagnant",
    "waterlogging",
    "damaged",
    "fallen",
    "streetlight",
    "darkness",
    "sewage",
)

BASE_SEVERITY_MAP = {
    "High": 1.0,
    "Medium": 0.6,
    "Low": 0.3,
}


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in metres between two GPS coordinates."""
    r = 6371000.0
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)
    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    return 2.0 * r * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))


def compute_severity(text_en: str, dept_base_severity: str) -> Tuple[float, str, Optional[str]]:
    """
    Assign severity S in [0, 1] using the rule-based hazard lexicon, falling back
    to the department's base severity. Returns (S, severity_band, matched_phrase).
    """
    lowered = (text_en or "").lower()
    for phrase in HIGH_HAZARD_PHRASES:
        if phrase in lowered:
            return 1.0, "High", phrase
    for phrase in MEDIUM_HAZARD_PHRASES:
        if phrase in lowered:
            return 0.6, "Medium", phrase

    base_val = BASE_SEVERITY_MAP.get(dept_base_severity, 0.3)
    band = dept_base_severity if dept_base_severity in BASE_SEVERITY_MAP else "Low"
    return base_val, band, None


def severity_band_from_score(s_val: float) -> str:
    """Map numeric severity S to High / Medium / Low band."""
    if s_val >= 0.85:
        return "High"
    if s_val >= 0.50:
        return "Medium"
    return "Low"


def compute_location_risk(lat: float, lng: float, pois: list) -> Tuple[float, Optional[str]]:
    """
    Compute location risk L in [0, 1] from proximity to schools and hospitals (OSM POIs).
    """
    if not pois:
        return 0.0, None

    best_risk = 0.0
    nearest_label = None
    for poi in pois:
        dist = haversine_meters(lat, lng, poi.latitude, poi.longitude)
        if dist <= 150.0:
            proximity = 1.0
        elif dist <= 500.0:
            proximity = max(0.0, 1.0 - (dist - 150.0) / 450.0)
        elif dist <= 800.0:
            proximity = 0.15
        else:
            proximity = 0.0

        weighted = min(1.0, proximity * float(poi.risk_weight or 1.0))
        if weighted > best_risk:
            best_risk = weighted
            nearest_label = f"Near {poi.poi_type} ({poi.name}, {int(round(dist))}m)"

    return round(best_risk, 3), nearest_label


def compute_age_score(created_at: datetime, now: datetime, sla_hours: int) -> float:
    """Normalize complaint age against department SLA hours: A = min(1, elapsed / SLA_hours)."""
    elapsed_hours = max(0.0, (now - created_at).total_seconds() / 3600.0)
    return round(min(1.0, elapsed_hours / max(sla_hours, 1)), 3)


def compute_weighted_priority(
    s: float,
    d: float,
    loc: float,
    age: float,
    weights: Tuple[float, float, float, float] = (0.40, 0.25, 0.20, 0.15),
    safety_floor: float = 70.0,
) -> float:
    """
    Compute P = 100 * (w_S*S + w_D*D + w_L*L + w_A*A), clamped to [0, 100].
    Critical life-safety hazards (S >= 0.95) receive a minimum floor so they
    immediately enter the High risk band even far from schools/hospitals.
    """
    ws, wd, wl, wa = weights
    score = 100.0 * (ws * s + wd * d + wl * loc + wa * age)
    if s >= 0.95:
        score = max(score, safety_floor)
    return round(min(100.0, max(0.0, score)), 2)


def risk_band_label(priority_score: float) -> str:
    """Return risk band label from Table 4.18."""
    if priority_score >= 70.0:
        return "High risk"
    if priority_score >= 50.0:
        return "Routine"
    return "Normal"


class MinHeapPriorityQueue:
    """
    Thread-safe min-heap priority queue keyed by (100 - P, created_ts, complaint_id).
    Uses versioned lazy deletion for O(log n) updates and O(1) root inspection.
    """

    def __init__(self) -> None:
        self._heap: List[Tuple[float, float, int, int]] = []
        self._versions: Dict[int, int] = {}
        self._lock = threading.Lock()

    def clear(self) -> None:
        with self._lock:
            self._heap.clear()
            self._versions.clear()

    def push_or_update(self, complaint_id: int, priority_score: float, created_at: datetime) -> None:
        with self._lock:
            version = self._versions.get(complaint_id, 0) + 1
            self._versions[complaint_id] = version
            key = round(100.0 - float(priority_score), 4)
            created_ts = created_at.timestamp() if created_at else 0.0
            heapq.heappush(self._heap, (key, created_ts, complaint_id, version))

    def remove(self, complaint_id: int) -> None:
        with self._lock:
            self._versions[complaint_id] = self._versions.get(complaint_id, 0) + 1

    def _discard_stale_top(self) -> None:
        while self._heap:
            _, _, cid, ver = self._heap[0]
            if self._versions.get(cid) != ver:
                heapq.heappop(self._heap)
            else:
                break

    def peek_top(self) -> Optional[Tuple[int, float]]:
        with self._lock:
            self._discard_stale_top()
            if not self._heap:
                return None
            key, _, cid, _ = self._heap[0]
            return cid, round(100.0 - key, 2)

    def pop_top(self) -> Optional[Tuple[int, float]]:
        with self._lock:
            self._discard_stale_top()
            if not self._heap:
                return None
            key, _, cid, _ = heapq.heappop(self._heap)
            self._versions[cid] = self._versions.get(cid, 0) + 1
            return cid, round(100.0 - key, 2)

    def ranked_ids(self) -> List[int]:
        with self._lock:
            active = [
                (key, ts, cid)
                for key, ts, cid, ver in self._heap
                if self._versions.get(cid) == ver
            ]
            active.sort()
            return [cid for _, _, cid in active]

    def rebuild(self, open_complaints: list) -> int:
        with self._lock:
            self._heap.clear()
            self._versions.clear()
            for comp in open_complaints:
                self._versions[comp.complaint_id] = 1
                key = round(100.0 - float(comp.priority_score), 4)
                ts = comp.created_at.timestamp() if comp.created_at else 0.0
                heapq.heappush(self._heap, (key, ts, comp.complaint_id, 1))
            return len(self._heap)

    def __len__(self) -> int:
        with self._lock:
            return sum(
                1 for _, _, cid, ver in self._heap if self._versions.get(cid) == ver
            )


priority_queue = MinHeapPriorityQueue()
