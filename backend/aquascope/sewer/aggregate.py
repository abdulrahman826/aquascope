"""Inspection-level aggregation of manual findings. Consecutive frames of one defect are correlated: a run of findings
with the same defect code on the same asset becomes ONE observation with a frame count, never several independent ones."""
from __future__ import annotations

MERGE_GAP_M = 1.0          # same defect within 1 m of chainage (or adjacent frames) = the same observation
NO_DEFECT = {"none"}
UNDECIDED = {"uncertain", None}


def _pos(p: dict) -> tuple:
    return (p.get("chainage_m") is None, p.get("chainage_m") or 0.0, p.get("frame_index") or 0)


def _adjacent(a: dict, b: dict) -> bool:
    if a.get("chainage_m") is not None and b.get("chainage_m") is not None:
        return b["chainage_m"] - a["chainage_m"] <= MERGE_GAP_M
    if a.get("frame_index") is not None and b.get("frame_index") is not None:
        return b["frame_index"] - a["frame_index"] <= 1
    return False


def aggregate(records: list[dict]) -> dict:
    """records: evidence records of kind manual_finding for one inspection (oldest first)."""
    usable = [r for r in records if r["payload"].get("image_quality") != "abstain_quality"]
    observations = []
    by_asset: dict[str, list[dict]] = {}
    for r in usable:
        by_asset.setdefault(r["payload"]["asset_id"], []).append(r)
    for asset, rs in sorted(by_asset.items()):
        rs.sort(key=lambda r: _pos(r["payload"]))
        cur = None
        for r in rs:
            p = r["payload"]
            if cur and cur["defect_code"] == p.get("defect_code") and _adjacent(cur["_last"], p):
                cur["n_findings"] += 1
                cur["evidence_ids"].append(r["evidence_id"])
                cur["end_m"] = p["chainage_m"] if p.get("chainage_m") is not None else cur["end_m"]
                cur["_last"] = p
                continue
            cur = {"asset_id": asset, "defect_code": p.get("defect_code"), "start_m": p.get("chainage_m"),
                   "end_m": p.get("chainage_m"), "n_findings": 1, "evidence_ids": [r["evidence_id"]],
                   "observation": p["observation"], "_last": p}
            observations.append(cur)
    for o in observations:
        o.pop("_last")
    codes = {o["defect_code"] for o in observations}
    defects = sorted(c for c in codes if c not in NO_DEFECT | UNDECIDED)
    if not usable:
        status, reason = "ABSTAIN_QUALITY", "every finding was recorded from an image that failed the quality gate"
    elif defects:
        status, reason = "DEFECT_CLASSES_PRESENT", "visible defect classes recorded: " + ", ".join(defects)
    elif codes & UNDECIDED:
        status, reason = "AMBIGUOUS", "some findings are undecided or have no defect code"
    else:
        status, reason = "NO_DEFECT_FOUND", "every usable finding recorded no visible defect"
    return {"status": status, "reason": reason, "defect_classes": defects, "observations": observations,
            "n_findings": len(records), "n_quality_abstained": len(records) - len(usable),
            "labels": ["Visible sewer defect." if defects else "No visible defect recorded.", "Human review required.",
                       "Not evidence about drinking-water pipes."]}
