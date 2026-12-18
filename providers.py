"""Optional direct reads. Never discover credentials from the host agent or a shared .env."""
import base64
import csv
from datetime import date
import json
import re
from urllib.parse import quote, urlencode, urlsplit
from urllib.request import build_opener, HTTPRedirectHandler, ProxyHandler, Request
from urllib.error import HTTPError, URLError

import vault
from vault import credential


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def post(url, auth, payload):
    return request_json(url, json.dumps(payload).encode(), {
        "Authorization": auth, "Content-Type": "application/json"})


def request_json(url, body, headers):
    req = Request(url, body, headers=headers)
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(req, timeout=60) as response:
            return json.load(response)
    except HTTPError as exc:
        raise ValueError(f"Provider HTTP {exc.code}. Check account and permissions.") from None
    except (URLError, OSError, ValueError):
        raise ValueError("No usable response. Check provider activity before retrying.") from None


def gsc(project, site, start, end, ai=False):
    if not site or not start or not end or date.fromisoformat(start) > date.fromisoformat(end):
        raise ValueError("Set gsc_site and supply a valid --start and --end")
    url = "https://www.googleapis.com/webmasters/v3/sites/" + quote(site, safe="") + "/searchAnalytics/query"
    args = dict(startDate=start, endDate=end, rowLimit=25000, dimensions=["query", "page"])
    if ai:
        args.update(type="web", scope="generativeAi", dimensions=["page"])
    data = post(url, "Bearer " + vault.google_token(project, "GSC_TOKEN"), args)
    rows = []
    for r in data.get("rows", []):
        if ai:
            row = dict(page=r["keys"][0], impressions=r["impressions"], clicks=r["clicks"])
        else:
            row = dict(query=r["keys"][0], page=r["keys"][1], impressions=r["impressions"],
                       clicks=r["clicks"], position=r["position"])
        rows.append(row)
    return rows, {"site": site, "start": start, "end": end, "scope": "Top rows only, up to 25000",
                  "search_scope": args.get("scope", "overall")}


def ga4(project, property_id, start, end):
    """Fetch channel-level counts only. Keep report limitations in the sidecar."""
    if not re.fullmatch(r"[1-9][0-9]*", str(property_id)):
        raise ValueError("Set ga4_property to a numeric property ID")
    if not start or not end or date.fromisoformat(start) > date.fromisoformat(end):
        raise ValueError("Supply a valid --start and --end")
    metrics = ["sessions", "engagedSessions", "keyEvents"]
    dimension = "sessionDefaultChannelGroup"
    url = f"https://analyticsdata.googleapis.com/v1beta/properties/{property_id}:runReport"
    data = post(url, "Bearer " + vault.google_token(project, "GA4_TOKEN"), {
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


def keywords(text):
    return list(dict.fromkeys(k.strip() for k in text.splitlines() if k.strip()))


def volume(project, location, language, path, approved):
    if not approved:
        raise ValueError("Paid request disabled. Review keywords and price before --allow-paid")
    if type(location) is not int or location <= 0 or not language:
        raise ValueError("Set location_code and language_code in project.json")
    terms = keywords(path.read_text() if hasattr(path, 'read_text') else path)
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


def exa(project, query, answer=False):
    payload = {"query": query}
    if not answer:
        payload.update(numResults=10, contents={"highlights": True})
    return request_json("https://api.exa.ai/" + ("answer" if answer else "search"),
                        json.dumps(payload).encode(), {"x-api-key": credential(project, "EXA_KEY"),
                                                     "Content-Type": "application/json"})


def research(project, provider, query):
    if provider == "exa":
        data = exa(project, query)
    else:
        data = post("https://api.tavily.com/search", "Bearer " + credential(project, "TAVILY_KEY"),
                    dict(query=query, search_depth="basic", max_results=10))
    return [dict(title=r.get("title") or r["url"], url=r["url"],
                 excerpt=r.get("content") or " ".join(r.get("highlights") or []))
            for r in data["results"]], dict(query=query, cost_usd=(data.get("costDollars") or {}).get("total"))


def visibility(project, query, brand, domain):
    data = exa(project, query, True)
    answer = data["answer"]
    if not answer.strip():
        raise ValueError("Empty answer. Excluded from the visibility sample.")
    urls = [c["url"] for c in data.get("citations", []) if c.get("url")]
    hosts = [(urlsplit(url).hostname or "").lower().rstrip(".") for url in urls]
    mentions = bool(re.search(r"(?<!\w)" + re.escape(brand) + r"(?!\w)", answer, re.I))
    cited = any(h == domain or h.endswith("." + domain) for h in hosts)
    return [dict(engine="Exa Answer", prompt=query, mentioned=int(mentions), cited=int(cited),
                 answer=answer, citations=" | ".join(urls))], dict(
        brand=brand, domain=domain, cost_usd=(data.get("costDollars") or {}).get("total"))


def apollo(project, kind, query, title=""):
    if kind == "companies":
        path = "mixed_companies/search"
        params = {"q_organization_keyword_tags[]": query, "page": 1, "per_page": 25}
    elif kind == "people":
        path = "mixed_people/api_search"
        params = {"q_organization_domains_list[]": query, "page": 1, "per_page": 25}
        if title:
            params["person_titles[]"] = title
    else:
        path = "people/match"
        params = {"id": query, "reveal_personal_emails": "false", "reveal_phone_number": "false"}
    data = request_json("https://api.apollo.io/api/v1/" + path + "?" + urlencode(params), b"{}",
                        {"x-api-key": credential(project, "APOLLO_KEY"), "Content-Type": "application/json"})
    if data.get("error"):
        raise ValueError("Apollo rejected the lookup. Check permissions and credits.")
    meta = dict(query=query, title=title)
    if kind == "companies":
        return [dict(company=r["name"], domain=r.get("primary_domain") or r.get("website_url"),
                     company_id=r["id"]) for r in data["organizations"]], meta
    if kind == "people":
        return [dict(person_id=r["id"], first_name=r.get("first_name"), title=r.get("title"),
                     company=(r.get("organization") or {}).get("name"), has_email=r.get("has_email"))
                for r in data["people"]], meta
    p = data["person"]
    if not p:
        return [], meta
    if p["id"] != query:
        raise ValueError("Apollo returned a different person. Check the ID.")
    return [dict(person_id=query, name=p.get("name"), title=p.get("title"), email=p.get("email"),
                 provider_status=p.get("email_status"), disposition="Check suppression and verify")], meta


def verify(project, email):
    params = urlencode(dict(api=credential(project, "MV_KEY"), email=email, timeout=15))
    data = request_json("https://api.millionverifier.com/api/v3/?" + params, None, {})
    if data.get("error") or (data.get("email") or "").casefold() != email.casefold():
        raise ValueError("Verification failed or returned a different address.")
    ok = data["result"] == "ok" and not data.get("role") and not data.get("free")
    return [dict(email=email, status="verified" if ok else "hold", result=data["result"],
                 role=data.get("role"), free=data.get("free"))], {}
