"""Offline reports over normalized exports. No remote dependencies."""
from collections import defaultdict
import csv
from decimal import Decimal, InvalidOperation
import html
import json
from pathlib import Path
import subprocess


def read_csv(path, required):
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        headers = [name.strip().lower().replace(" ", "_") for name in reader.fieldnames or []]
        if len(set(headers)) != len(headers) or "" in headers:
            raise ValueError("Duplicate or empty columns")
        reader.fieldnames = headers
        missing = set(required.split()) - set(headers)
        if missing:
            raise ValueError("Missing columns: " + ", ".join(sorted(missing)))
        rows = []
        for row in reader:
            if None in row or None in row.values():
                raise ValueError(f"Malformed row {reader.line_num}")
            row = {k: v.strip() for k, v in row.items()}
            if any(not row[k] for k in required.split()):
                raise ValueError(f"Empty required field on row {reader.line_num}")
            rows.append(row)
        if not rows:
            raise ValueError("No data rows")
        return rows


def number(s):
    try:
        n = Decimal(s)
    except InvalidOperation:
        raise ValueError("Expected a plain number without currency or thousands separators") from None
    if not n.is_finite() or n < 0:
        raise ValueError("Expected a finite, nonnegative number")
    return n


def ratio(a, b, scale=1):
    return round(Decimal(a) * scale / b, 2) if b else None


def spend(rows):
    groups = defaultdict(lambda: [Decimal(0)] * 4)
    for r in rows:
        key = (r["campaign"], r.get("search_term", ""))
        for i, field in enumerate(("cost", "clicks", "conversions", "value")):
            if field in r:
                groups[key][i] += number(r[field])
    result = []
    for (campaign, term), (cost, clicks, conversions, value) in groups.items():
        result.append(dict(campaign=campaign, search_term=term, cost=cost, clicks=clicks,
                           conversions=conversions, cpc=ratio(cost, clicks),
                           cpa=ratio(cost, conversions), conversion_pct=ratio(conversions, clicks, 100),
                           roas=ratio(value, cost) if "value" in rows[0] else None,
                           review_spend=cost > 0 and conversions == 0))
    return sorted(result, key=lambda r: r["cost"], reverse=True)


def channels(rows):
    groups = defaultdict(lambda: [Decimal(0)] * 3)
    for row in rows:
        sessions, engaged, events = (number(row[k]) for k in
                                     ("sessions", "engaged_sessions", "key_events"))
        if engaged > sessions:
            raise ValueError("Engaged sessions exceed sessions. Check the report grain")
        counts = groups[row["channel"]]
        counts[0] += sessions
        counts[1] += engaged
        counts[2] += events
    total = sum(v[0] for v in groups.values())
    result = [dict(channel=k, sessions=s, share_pct=ratio(s, total, 100),
                   engaged_sessions=e, engagement_pct=ratio(e, s, 100),
                   key_events=n, events_per_100_sessions=ratio(n, s, 100))
              for k, (s, e, n) in groups.items()]
    return sorted(result, key=lambda r: r["sessions"], reverse=True)


def search(rows):
    out = []
    for r in rows:
        imp, clicks, position = map(number, (r["impressions"], r["clicks"], r["position"]))
        if clicks > imp:
            raise ValueError("More clicks than impressions, check the export")
        out.append(dict(query=r["query"], page=r["page"], impressions=imp, clicks=clicks,
                        ctr_pct=ratio(clicks, imp, 100), position=position,
                        review=4 <= position <= 15 and imp > 0))
    return sorted(out, key=lambda r: (r["review"], r["impressions"]), reverse=True)


def visibility(rows):
    totals = defaultdict(lambda: [0, 0, 0])
    for r in rows:
        if r["mentioned"] not in ("0", "1") or r["cited"] not in ("0", "1"):
            raise ValueError("Use 0 or 1 for observed mention and citation flags")
        v = totals[r["engine"]]
        v[0] += 1
        v[1] += int(r["mentioned"])
        v[2] += int(r["cited"])
    return [dict(engine=k, answers=n, mentions=m, citations=c,
                 mention_pct=ratio(m, n, 100), citation_pct=ratio(c, n, 100))
            for k, (n, m, c) in totals.items()]


def gaps(rows):
    cells = defaultdict(lambda: {"buyer": {}, "ad": {}})
    for r in rows:
        group, score = r["kind"], number(r["strength"])
        if group not in ("buyer", "ad") or score not in (1, 2, 3):
            raise ValueError("Expected buyer or ad and strength from 1 to 3")
        items = cells[r["persona"], r["theme"]][group]
        items[r["source_id"]] = max(items.get(r["source_id"], 0), score)
    def total(cell, key):
        return sum(cell[key].values())
    def peak(key):
        return max(total(c, key) for c in cells.values()) or 1
    demand, coverage = peak("buyer"), peak("ad")
    out = []
    for (persona, theme), c in cells.items():
        gap = total(c, "buyer") / demand * (1 - total(c, "ad") / coverage)
        out.append(dict(persona=persona, theme=theme, buyers=len(c["buyer"]), ads=len(c["ad"]),
                        gap=round(gap, 3) if len(c["buyer"]) >= 2 else None))
    return sorted(out, key=lambda r: (r["gap"] is not None, r["gap"]), reverse=True)


def contacts(rows):
    # A later opt-out also suppresses earlier rows. Never infer deliverability.
    seen = {}
    for r in rows:
        key = r["email"].casefold()
        if r["suppressed"] not in ("0", "1"):
            raise ValueError("Every suppression flag must be 0 or 1")
        state = seen.setdefault(key, {"email": key, "events": 0, "suppressed": False, "verified": True})
        state["events"] += 1
        state["suppressed"] |= r["suppressed"] == "1"
        state["verified"] &= r["status"].casefold() == "verified"
    return [dict(**v, disposition="exclude" if v["suppressed"] else
                 "review" if v["verified"] and v["email"].count("@") == 1 else "hold")
            for v in seen.values()]


def accounts(path):
    script = Path(__file__).parent / "skills/tam-map/scripts/rank.mjs"
    with path.open() as source:
        proc = subprocess.run(["node", str(script)], stdin=source, capture_output=True, text=True,
                              timeout=60, env={"PATH": __import__("os").environ["PATH"]})
    if proc.returncode:
        raise ValueError("Check the accounts.json schema, dates, and installed Node version")
    return json.loads(proc.stdout)


REPORTS = {
    "channels": ("channel sessions engaged_sessions key_events", channels),
    "ads": ("campaign cost clicks conversions", spend),
    "search": ("query page impressions clicks position", search),
    "visibility": ("engine prompt mentioned cited", visibility),
    "gaps": ("persona theme kind source_id strength", gaps),
    "contacts": ("email suppressed status", contacts),
}


def report(kind, source):
    if kind == "accounts":
        return accounts(source)
    required, fn = REPORTS[kind]
    return fn(read_csv(source, required))


def dashboard(title, rows):
    def cell(v):
        return html.escape(str(v)) if v is not None else "—"
    heads = "".join(f'<th>{cell(k.replace("_", " "))}</th>' for k in rows[0])
    body = "".join("<tr>" + "".join(f"<td>{cell(r[k])}</td>" for k in rows[0]) + "</tr>" for r in rows)
    return f"""<!doctype html><html lang="en"><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>{cell(title)}</title><style>
body{{font:15px system-ui;color:#162f35;background:#f5f6f2;margin:4vw}}
small{{color:#277260;font-weight:650;letter-spacing:.08em}}
table{{border-collapse:collapse;background:white;width:100%;font-variant-numeric:tabular-nums}}
th,td{{padding:.8rem;text-align:left;border-bottom:1px solid #e4e9e5}}
th{{background:#15433d;color:#fff;white-space:nowrap;text-transform:capitalize}}
div{{overflow:auto}}tr:hover{{background:#ecf6f2}}
</style><small>OMEGA POINT &nbsp; / &nbsp; PRIVATE WORKING REPORT</small>
<h1>{cell(title)}</h1><p>{len(rows)} rows · A dash indicates unavailable data or an undefined ratio.</p>
<div><table><thead><tr>{heads}</tr></thead><tbody>{body}</tbody></table></div></html>"""
