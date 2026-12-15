"""Optional direct reads. Never discover credentials from the host agent or a shared .env."""
import base64
import csv
from datetime import date
import json
import os
import re
from urllib.parse import quote
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request
from urllib.error import HTTPError, URLError


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def post(url, auth, payload):
    req = Request(url, json.dumps(payload).encode(), headers={
        "Authorization": auth, "Content-Type": "application/json"})
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(req, timeout=60) as response:
            return json.load(response)
    except HTTPError as exc:
        raise ValueError(f"Provider HTTP {exc.code}. Check account and permissions.") from None
    except (URLError, TimeoutError, json.JSONDecodeError):
        raise ValueError("No usable response. Check provider activity before retrying.") from None


def credential(project, name):
    key = "OP_" + project.upper().replace("-", "_") + "_" + name
    value = os.environ.get(key)
    if not value:
        raise ValueError(f"Set {key} outside the project")
    return value


def gsc(project, site, start, end):
    if not site or not start or not end or date.fromisoformat(start) > date.fromisoformat(end):
        raise ValueError("Set gsc_site and supply a valid --start and --end")
    url = "https://www.googleapis.com/webmasters/v3/sites/" + quote(site, safe="") + "/searchAnalytics/query"
    data = post(url, "Bearer " + credential(project, "GSC_TOKEN"),
                dict(startDate=start, endDate=end, dimensions=["query", "page"], rowLimit=25000))
    rows = [dict(query=r["keys"][0], page=r["keys"][1], impressions=r["impressions"],
                 clicks=r["clicks"], position=r["position"]) for r in data.get("rows", [])]
    return rows, {"site": site, "start": start, "end": end, "scope": "Top rows only, up to 25000"}


def ga4(project, property_id, start, end):
    """Fetch channel-level counts only. Keep report limitations in the sidecar."""
    if not re.fullmatch(r"[1-9][0-9]*", str(property_id)):
        raise ValueError("Set ga4_property to a numeric property ID")
    if not start or not end or date.fromisoformat(start) > date.fromisoformat(end):
        raise ValueError("Supply a valid --start and --end")
    metrics = ["sessions", "engagedSessions", "keyEvents"]
    dimension = "sessionDefaultChannelGroup"
    url = f"https://analyticsdata.googleapis.com/v1beta/properties/{property_id}:runReport"
    data = post(url, "Bearer " + credential(project, "GA4_TOKEN"), {
        "dateRanges": [{"startDate": start, "endDate": end}],
        "dimensions": [{"name": dimension}],
        "metrics": [{"name": m} for m in metrics],
        "limit": "1000",
    })
    raw = data.get("rows", [])
    if data.get("rowCount", 0) != len(raw):
        raise ValueError("Incomplete GA4 report. Check the date range")
    if ([m["name"] for m in data["metricHeaders"]] != metrics or
            [d["name"] for d in data["dimensionHeaders"]] != [dimension]):
        raise ValueError("Unexpected GA4 columns")
    rows = []
    for r in raw:
        channel, = r["dimensionValues"]
        sessions, engaged, events = r["metricValues"]
        rows.append(dict(channel=channel["value"], sessions=sessions["value"],
                         engaged_sessions=engaged["value"], key_events=events["value"]))
    meta = data.get("metadata", {})
    return rows, {"property": str(property_id), "start": start, "end": end,
                  "time_zone": meta.get("timeZone"),
                  "thresholding": meta.get("subjectToThresholding", False),
                  "other_row_loss": meta.get("dataLossFromOtherRow", False),
                  "sampling": meta.get("samplingMetadatas", [])}


def volume(project, location, language, path, approved):
    if not approved:
        raise ValueError("Paid request disabled. Review keywords and price before --allow-paid")
    if type(location) is not int or location <= 0 or not language:
        raise ValueError("Set location_code and language_code in project.json")
    terms = list(dict.fromkeys(k.strip() for k in path.read_text().splitlines() if k.strip()))
    if not 1 <= len(terms) <= 100:
        raise ValueError("Use 1 to 100 distinct keywords per paid request")
    login = credential(project, "DFS_LOGIN") + ":" + credential(project, "DFS_PASSWORD")
    data = post("https://api.dataforseo.com/v3/keywords_data/google_ads/search_volume/live",
                "Basic " + base64.b64encode(login.encode()).decode(),
                [dict(keywords=terms, language_code=language, location_code=location)])
    tasks = data.get("tasks") or []
    if data.get("status_code") != 20000 or len(tasks) != 1 or tasks[0].get("status_code") != 20000:
        raise ValueError("DataForSEO task failed. Check the provider before retrying")
    fields = ("keyword", "search_volume", "competition", "cpc")
    return [{k: item.get(k) for k in fields} for item in tasks[0].get("result") or []], {
        "location_code": location, "language_code": language, "cost_usd": data.get("cost"),
        "task_id": tasks[0].get("id")}


def save_export(path, rows):
    if not rows:
        raise ValueError("No rows returned. No export was created")
    with path.open("x", newline="", encoding="utf-8") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
