"""Fit Score (M2) — weighted match against ICP (APEX_M2 §3.1)."""

from __future__ import annotations

from typing import Any

SIZE_ORDER = ["startup", "smb", "mid-market", "enterprise"]

# Rough ordering for "adjacent" funding stage (§3.1 Funding: Adjacent = 5/10 of tier max → 0.5 normalized)
_FUNDING_RANK = {
    "pre-seed": 0,
    "preseed": 0,
    "seed": 1,
    "series a": 2,
    "series_a": 2,
    "series b": 3,
    "series_b": 3,
    "series c": 4,
    "series_c": 4,
    "growth": 5,
    "ipo": 6,
}


def _norm_funding(s: str | None) -> str | None:
    if not s:
        return None
    x = s.lower().strip().replace("-", " ")
    x = x.replace("series a", "series_a").replace("series b", "series_b").replace("series c", "series_c")
    return x


def _funding_rank(s: str | None) -> int | None:
    n = _norm_funding(s)
    if not n:
        return None
    return _FUNDING_RANK.get(n)


def industry_factor(company: dict[str, Any], icp: dict[str, Any]) -> float:
    """§3.1: Exact 1.0 / Related 0.48 / No match 0. If ICP omits industries → neutral 1.0."""
    inds = [str(x).lower().strip() for x in (icp.get("industries") or []) if x]
    cind = (company.get("industry") or "").lower().strip()
    if not inds:
        return 1.0
    if not cind:
        return 0.0
    for i in inds:
        if not i:
            continue
        if i == cind or i in cind or cind in i:
            return 1.0
    c_tokens = set(cind.replace("/", " ").replace(",", " ").split())
    for i in inds:
        parts = set(i.replace("/", " ").split())
        if c_tokens & parts:
            return 0.48
    return 0.0


def size_factor(company: dict[str, Any], icp: dict[str, Any]) -> float:
    """§3.1: Exact 1.0 / ±1 tier 0.5 / No match 0."""
    sizes = [str(x).lower().strip() for x in (icp.get("company_sizes") or []) if x]
    cs = (company.get("size") or "").lower().strip()
    if not sizes:
        return 1.0
    if not cs:
        return 0.0
    if cs in sizes:
        return 1.0
    try:
        ci = SIZE_ORDER.index(cs)
    except ValueError:
        return 0.0
    best = 0.0
    for s in sizes:
        try:
            si = SIZE_ORDER.index(s)
        except ValueError:
            continue
        if abs(ci - si) == 1:
            best = max(best, 0.5)
    return best


def location_factor(company: dict[str, Any], icp: dict[str, Any]) -> float:
    """§3.1: Same country 1.0 / Same region 8/15 / No 0. Heuristic when country/region unknown."""
    locs = [str(x).lower().strip() for x in (icp.get("locations") or []) if x]
    country = (company.get("country") or "").lower().strip()
    loc = (company.get("location") or "").lower().strip()
    blob = f"{country} {loc}".strip()
    if not locs:
        return 1.0
    if not blob:
        return 0.0
    for l in locs:
        if not l:
            continue
        if l in blob or (country and l in country) or (country and country in l):
            return 1.0
    for l in locs:
        lp = set(l.replace(",", " ").split())
        bp = set(blob.replace(",", " ").split())
        if len(lp & bp) >= 1 and max(len(x) for x in lp & bp) > 2:
            return 8.0 / 15.0
    return 0.0


def _growth_signal_evidence(icp_signals: list[str], triggers: list[dict[str, Any]]) -> int:
    """Count how many distinct ICP growth_signals are supported by triggers (max 4 for 20 pts)."""
    if not icp_signals:
        return 0
    blob = " ".join(
        f"{t.get('type', '')} {t.get('title', '')} {t.get('weight', '')}" for t in (triggers or []) if isinstance(t, dict)
    ).lower()
    matched = 0
    for raw in icp_signals:
        s = str(raw).lower().strip()
        if not s:
            continue
        ok = False
        if s in blob:
            ok = True
        elif s == "hiring" and any(k in blob for k in ("hire", "hiring", "job", "vp ", "open role")):
            ok = True
        elif s == "funding" and any(k in blob for k in ("funding", "series", "raised", "round", "invest")):
            ok = True
        elif s == "expansion" and any(k in blob for k in ("expansion", "launch", "region", "market", "new office", "apac", "emea")):
            ok = True
        elif s in ("growth", "scaling") and any(k in blob for k in ("growth", "scale", "grow")):
            ok = True
        if ok:
            matched += 1
    return min(matched, 4)


def growth_factor(company: dict[str, Any], icp: dict[str, Any]) -> float:
    """§3.1: +5 per matching signal, max 20 → normalized 0–1."""
    signals = icp.get("growth_signals") or []
    if not signals:
        return 1.0
    triggers = company.get("triggers") or []
    n = _growth_signal_evidence([str(x) for x in signals], triggers if isinstance(triggers, list) else [])
    return min(1.0, (5.0 * n) / 20.0)


def tech_factor(company: dict[str, Any], icp: dict[str, Any]) -> float:
    """§3.1: +2 per matching tool, max 10 → normalized 0–1."""
    tech = icp.get("likely_tech_stack") or icp.get("tech_stack") or []
    if not tech:
        return 1.0
    blob = f"{company.get('description', '')} {company.get('industry', '')}".lower()
    n = 0
    for t in tech:
        if not t:
            continue
        tl = str(t).lower().strip()
        if tl and tl in blob:
            n += 1
    return min(1.0, (2.0 * min(n, 5)) / 10.0)


def funding_factor(company: dict[str, Any], icp: dict[str, Any]) -> float:
    """§3.1: Match 1.0 / Adjacent 0.5 / No 0."""
    want = [str(x).lower().strip() for x in (icp.get("funding_stages") or []) if x]
    if not want:
        return 1.0
    stage = company.get("funding_stage")
    if not stage:
        return 0.0
    sn = _norm_funding(str(stage))
    if not sn:
        return 0.0
    if any(w in sn or sn in w for w in want if w):
        return 1.0
    r = _funding_rank(sn)
    if r is None:
        return 0.0
    for w in want:
        wr = _funding_rank(w)
        if wr is not None and abs(r - wr) == 1:
            return 0.5
    return 0.0


def calculate_fit_score(company: dict[str, Any], icp: dict[str, Any]) -> int:
    """
    §3.1 pseudocode: weighted sum then ×100, cap 100.
    company should include: industry, size, country, location, description, triggers, funding_stage.
    """
    ind = industry_factor(company, icp)
    sz = size_factor(company, icp)
    loc = location_factor(company, icp)
    gr = growth_factor(company, icp)
    tech = tech_factor(company, icp)
    fund = funding_factor(company, icp)

    score = 0.25 * ind + 0.20 * sz + 0.15 * loc + 0.20 * gr + 0.10 * tech + 0.10 * fund
    return max(0, min(100, round(score * 100)))


def priority_score(fit: int, contact: int) -> int:
    """§3.2: (Fit × 0.6) + (Contact × 0.4)."""
    return round(0.6 * fit + 0.4 * contact)
