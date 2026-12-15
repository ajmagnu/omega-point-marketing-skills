"""Optional direct reads. Never discover credentials from the host agent or a shared .env."""
import base64
import csv
from datetime import date
import json
import os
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
