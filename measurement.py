"""Validated local snapshots for comparable marketing reviews."""
import csv
from datetime import date
import io
from decimal import Decimal
import re
from urllib.parse import urlsplit

from reports import channels, number, ratio, search, visibility

# Rows in a snapshot cover one window. Each outreach count is unique within a cohort.
SCHEMAS = {
    "search": "query page impressions clicks position",
    "ai_search": "page impressions clicks",
    "channels": "channel sessions engaged_sessions key_events",
    "visibility": "engine prompt mentioned cited",
    "leads": "source campaign inquiries qualified meetings won",
    "outreach": "campaign sent delivered replies positive meetings won",
    "volume": "keyword search_volume",
    "research": "title url",
    "companies": "company domain",
    "people": "person_id first_name title company",
    "enrichment": "person_id name email",
    "verify": "email status",
}
MEASURES = ("search", "ai_search", "visibility", "channels", "outreach", "leads")


def period(start, end):
    if not start or not end or date.fromisoformat(start) > date.fromisoformat(end):
        raise ValueError("Choose a valid reporting period.")
    return start, end


def domain(value):
    name = (urlsplit(value if "://" in value else "//"+value).hostname or "").lower().rstrip(".")
    if not re.fullmatch(r"(?:[a-z0-9][a-z0-9-]{0,62}\.)+[a-z]{2,63}", name):
        raise ValueError("Enter the website domain, such as example.com.")
    return name.removeprefix("www.")


def parse(kind, text):
    reader = csv.DictReader(io.StringIO(text.lstrip("\ufeff"), newline=""), strict=True)
    names = [k.strip().lower().replace(" ", "_") for k in reader.fieldnames or []]
    if len(names) != len(set(names)) or "" in names:
        raise ValueError("Each column needs a unique name.")
    reader.fieldnames = names
    required = SCHEMAS[kind].split()
    missing = set(required) - set(names)
    if missing:
        raise ValueError("Missing columns — " + ", ".join(sorted(missing)))
    rows = []
    for row in reader:
        if None in row or None in row.values() or any(not row[k].strip() for k in required):
            raise ValueError(f"Check column count and required values on line {reader.line_num}.")
        if len(rows) >= 50000:
            raise ValueError("Split exports into at most 50,000 rows per snapshot.")
        rows.append({k: v.strip() for k, v in row.items()})
    if not rows:
        raise ValueError("The file contains no data rows.")
    if kind == "volume":
        for row in rows:
            number(row["search_volume"])
    return rows


def outreach(rows):
    result = []
    seen = set()
    for r in rows:
        key = r["campaign"].casefold()
        if key in seen:
            raise ValueError("Use one row per campaign and exclude total rows.")
        seen.add(key)
        counts = [number(r[k]) for k in SCHEMAS["outreach"].split()[1:]]
        if any(x != int(x) for x in counts) or counts != sorted(counts, reverse=True):
            raise ValueError("Count unique prospects at each stage, from sent through won. Counts must decrease or stay flat.")
        s, d, rpl, p, m, w = map(int, counts)
        result.append(dict(campaign=r["campaign"], sent=s, delivered=d, replies=rpl, positive=p,
                           meetings=m, won=w, reply_pct=ratio(rpl, d, 100),
                           meeting_pct=ratio(m, d, 100), win_pct=ratio(w, s, 100)))
    return result


def ai_search(rows):
    result = []
    for r in rows:
        imp, clicks = number(r["impressions"]), number(r["clicks"])
        if clicks > imp:
            raise ValueError("Check clicks and impressions.")
        result.append(dict(page=r["page"], impressions=imp, clicks=clicks, ctr_pct=ratio(clicks, imp, 100)))
    return sorted(result, key=lambda r: -r["clicks"])


def summary(kind, rows):
    if not rows:
        raise ValueError("No results. Check filters and access before retrying.")
    def total(field):
        return sum((number(str(row[field])) for row in rows), Decimal(0))
    if kind in ("search", "ai_search"):
        (search if kind == "search" else ai_search)(rows)
        imp, clicks = total("impressions"), total("clicks")
        if any(x != int(x) for x in (imp, clicks)):
            raise ValueError("Impressions and clicks must be whole counts.")
        return {"Clicks": int(clicks), "Impressions": int(imp), "CTR %": ratio(clicks, imp, 100)}
    if kind == "visibility":
        visibility([{**r, "mentioned": str(r["mentioned"]), "cited": str(r["cited"])} for r in rows])
        return {"Answers": len(rows), "Mention %": ratio(total("mentioned"), len(rows), 100),
                "Citation %": ratio(total("cited"), len(rows), 100)}
    if kind == "channels":
        channels(rows)
        organic = [r for r in rows if r["channel"].casefold() == "organic search"]
        return {"Sessions": total("sessions"), "Key events": total("key_events"),
                "Organic events": sum(number(r["key_events"]) for r in organic) if organic else None}
    if kind == "leads":
        seen = set()
        for row in rows:
            key = (row["source"].casefold(), row["campaign"].casefold())
            if key in seen:
                raise ValueError("Use one row per source and campaign.")
            seen.add(key)
            counts = [number(row[k]) for k in ("inquiries", "qualified", "meetings", "won")]
            if any(n != int(n) for n in counts) or counts != sorted(counts, reverse=True):
                raise ValueError("Count unique inquiries through each successive stage.")
        return {"Inquiries": int(total("inquiries")), "Qualified": int(total("qualified")),
                "Meetings": int(total("meetings")), "Won": int(total("won")),
                "Qualified %": ratio(total("qualified"), total("inquiries"), 100)}
    if kind == "outreach":
        outreach(rows)
        return {"Sent": int(total("sent")), "Delivered": int(total("delivered")), "Replies": int(total("replies")),
                "Positive": int(total("positive")), "Meetings": int(total("meetings")), "Won": int(total("won")),
                "Reply %": ratio(total("replies"), total("delivered"), 100),
                "Meeting %": ratio(total("meetings"), total("delivered"), 100)}
    return {"Rows": len(rows)}
