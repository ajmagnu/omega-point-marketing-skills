"""Project policy, capability routing and a durable SQLite usage ledger."""
from contextlib import contextmanager
import csv
import hashlib
from datetime import datetime, timezone
from decimal import Decimal
import json
import os
import re
import sqlite3
from tempfile import NamedTemporaryFile

import measurement
from ops import inside, workspace
import providers
import vault

VENDORS = {
    "csv": ("CSV import", []),
    "gsc": ("Search Console", ["GSC_TOKEN"]),
    "ga4": ("Google Analytics 4", ["GA4_TOKEN"]),
    "dataforseo": ("DataForSEO", ["DFS_LOGIN", "DFS_PASSWORD"]),
    "exa": ("Exa", ["EXA_KEY"]),
    "tavily": ("Tavily", ["TAVILY_KEY"]),
    "apollo": ("Apollo", ["APOLLO_KEY"]),
    "mv": ("MillionVerifier", ["MV_KEY"]),
}
# A capability is the unit of routing and authorization, even for a shared account.
ROUTES = {
    "search": ("Search performance", "Search & AI", ["gsc"], "seo", ""),
    "ai_search": ("Google AI traffic", "Search & AI", ["gsc"], "ai-search", ""),
    "visibility": ("Answer visibility", "Search & AI", ["exa"], "ai-search", "Buyer question"),
    "channels": ("Channel outcomes", "Search & AI", ["ga4"], "analytics-dashboard", ""),
    "volume": ("Keyword volume", "Search & AI", ["dataforseo"], "ai-seo-tool", "Keywords, one per line"),
    "research": ("Web research", "Research", ["exa", "tavily"], "seo", "Search query"),
    "companies": ("Company discovery", "Outreach", ["apollo"], "tam-map", "Industry keyword"),
    "people": ("Decision makers", "Outreach", ["apollo"], "enrichment-tables", "Company domain"),
    "enrichment": ("Contact enrichment", "Outreach", ["apollo"], "enrichment-tables", "Apollo person ID"),
    "verify": ("Email verification", "Outreach", ["mv"], "outbound", "Business email"),
    "leads": ("Qualified inquiries", "Measurement", [], "analytics-dashboard", ""),
    "outreach": ("Campaign outcomes", "Outreach", [], "outbound", ""),
}
PAID = {"dataforseo", "exa", "tavily", "apollo", "mv"}
FIELDS = {"gsc": ["gsc_site"], "ga4": ["ga4_property"], "dataforseo": ["location_code", "language_code"]}
PRESETS = {"growth": list(ROUTES), "organic": ["search", "ai_search", "visibility", "channels", "volume", "research", "leads"],
           "pipeline": ["research", "companies", "people", "enrichment", "verify", "outreach", "leads"]}


def now():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def micros(value):
    n = measurement.number(str(value))
    if n > 1000000 or n.as_tuple().exponent < -6:
        raise ValueError("Use a USD amount up to 1,000,000 with at most six decimals.")
    return int(n * 1000000)


def usd(value):
    return value / 1000000


def encode(obj):
    return json.dumps(obj, default=str, ensure_ascii=False, allow_nan=False)


def write(path, data):
    with NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as f:
        f.write(data)
    os.replace(f.name, path)


def load(slug):
    project, cfg = workspace(slug)
    # Migrate earlier explicit opt-ins without extending them to new capabilities.
    if "routes" not in cfg:
        cfg["routes"] = {k: dict(provider=("dataforseo" if p == "volume" else p))
                         for k, p in (("search", "gsc"), ("channels", "ga4"), ("volume", "volume"))
                         if p in cfg["enabled"]}
    return project, cfg


def save(project, cfg):
    cfg["enabled"] = [("volume" if k == "volume" else r["provider"])
                      for k, r in cfg["routes"].items() if r["provider"] != "csv"]
    cfg["enabled"] = sorted(set(cfg["enabled"]))
    write(inside(project, "project.json"), json.dumps(cfg, indent=2) + "\n")


def setup(slug, data, create=False):
    name = data["name"].strip()
    site = measurement.domain(data["domain"]) if data.get("domain") else ""
    preset = data.get("preset", "growth")
    if not name or len(name) > 100 or preset not in PRESETS:
        raise ValueError("Check the project name and template.")
    budget = micros(data.get("budget", 0))
    routes = {k: {"provider": "csv"} for k in PRESETS[preset]}
    if create and "stack" in data:
        template = data["stack"]
        if not isinstance(template, dict) or set(template) != {"version", "sources"} or template["version"] != 1:
            raise ValueError("Choose a valid stack template.")
        sources = template["sources"]
        if not isinstance(sources, dict) or not sources or any(
                k not in ROUTES or v not in ("csv", *ROUTES[k][2]) for k,v in sources.items()):
            raise ValueError("Unknown source or unsupported operation in the template.")
        routes = {k: {"provider": v} for k, v in sources.items()}
    if create:
        workspace(slug, True)
    project, cfg = load(slug)
    if create:
        cfg.update(routes=routes,
                   gsc_site=("sc-domain:" + site) if site else None)
    cfg.update(name=name, domain=site, budget=budget)
    save(project, cfg)
    if "brief" in data:
        write(inside(project, "brief.md"), data["brief"].strip() + "\n")


def configure(slug, kind, data):
    project, cfg = load(slug)
    vendor = data["provider"]
    if vendor not in ["off", "csv", *ROUTES[kind][2]]:
        raise ValueError("This provider does not support the selected operation.")
    if vendor == "off":
        cfg["routes"].pop(kind, None)
    else:
        for f in FIELDS.get(vendor, []):
            val = str(data.get(f) or "").strip()
            if f == "location_code":
                val = int(val)
                if val <= 0:
                    raise ValueError("Use a positive location code.")
            if f == "language_code" and not re.fullmatch("[a-z]{2,3}(-[A-Za-z]+)?", val):
                raise ValueError("Enter a language code, such as en.")
            if f == "ga4_property" and not re.fullmatch("[1-9][0-9]*", val):
                raise ValueError("Use the numeric GA4 property ID.")
            if f == "gsc_site" and not val.startswith(("sc-domain:", "https://", "http://")):
                raise ValueError("Use a Search Console domain property or URL prefix.")
            cfg[f] = val
        price = micros(data.get("price") or 0) if vendor in PAID else 0
        if vendor in FIELDS:
            for route in cfg["routes"].values():
                if route["provider"] == vendor:
                    route["changed"] = now()
        cfg["routes"][kind] = dict(provider=vendor, reserve=price, changed=now())
    save(project, cfg)


def secrets_for(slug, vendor):
    result = {}
    for key in VENDORS[vendor][1]:
        source = ""
        if os.environ.get(vault.env_name(slug, key)):
            source = "Environment"
        elif vault.entry(slug, key):
            source = "Vault"
        elif vendor in vault.GOOGLE and vault.entry(slug, vendor.upper()+"_OAUTH"):
            source = "Google OAuth"
        result[key] = source
    return result


def change_keys(slug, vendor, values, remove=False):
    project, cfg = load(slug)
    if vendor not in VENDORS or vendor == "csv":
        raise ValueError("Invalid provider.")
    keys = VENDORS[vendor][1]
    if remove:
        for kind, route in list(cfg["routes"].items()):
            if route["provider"] == vendor:
                cfg["routes"][kind] = {"provider": "csv"}
        save(project, cfg)
        if vendor in vault.GOOGLE:
            for state, req in list(vault.PENDING.items()):
                if req[1:3] == (slug, vendor):
                    del vault.PENDING[state]
        if vault.backend():
            for key in keys + ([vendor.upper()+"_OAUTH"] if vendor in vault.GOOGLE else []):
                vault.entry(slug, key, "")
        return
    if not values or any(k not in keys or not isinstance(v, str) or not v.strip() or
                         len(v) > 8192 or "\n" in v or "\r" in v or os.getenv(vault.env_name(slug, k))
                         for k, v in values.items()):
        raise ValueError("Check the fields and remove any environment override first.")
    for key, value in values.items():
        vault.entry(slug, key, value.strip())
    for r in cfg["routes"].values():
        if r["provider"] == vendor:
            r["changed"] = now()
    save(project, cfg)


@contextmanager
def ledger(project):
    path = inside(project, "usage.sqlite3")
    db = sqlite3.connect(path, timeout=10)
    db.row_factory = sqlite3.Row
    try:
        db.execute("""CREATE TABLE IF NOT EXISTS runs (
            id INTEGER PRIMARY KEY, stamp TEXT, kind TEXT, vendor TEXT, state TEXT,
            charge INTEGER, basis TEXT, start TEXT, end TEXT, file TEXT, n INTEGER, metrics TEXT, series TEXT)""")
        if "series" not in {r[1] for r in db.execute("PRAGMA table_info(runs)")}:
            db.execute("ALTER TABLE runs ADD COLUMN series TEXT")
        with db:
            yield db
    finally:
        db.close()


def used(db, stamp):
    return db.execute("SELECT COALESCE(SUM(charge),0) FROM runs WHERE stamp LIKE ?",
                      (stamp[:7]+"%",)).fetchone()[0]


def reserve(project, kind, route, cfg, start, end, approved):
    vendor = route["provider"]
    amount = route.get("reserve", 0) if vendor in PAID else 0
    if vendor in PAID and (not approved or amount <= 0):
        raise ValueError("Set a per-call USD reserve and approve this paid request first.")
    stamp = now()
    with ledger(project) as db:
        db.execute("BEGIN IMMEDIATE")
        if amount and used(db, stamp) + amount > cfg.get("budget", 0):
            raise ValueError("This request exceeds the remaining monthly budget.")
        return db.execute("""INSERT INTO runs(stamp,kind,vendor,state,charge,basis,start,end)
            VALUES (?,?,?,'pending',?,?,?,?)""",
            (stamp, kind, vendor, amount, "reserve" if amount else "free", start, end)).lastrowid


def history(project):
    with ledger(project) as db:
        rows = db.execute("SELECT * FROM runs ORDER BY id DESC LIMIT 150").fetchall()
        spend = used(db, now())
        latest = []
        for kind in measurement.MEASURES:
            # Newer imports of the same window replace the prior snapshot in the review.
            row = db.execute("""SELECT * FROM runs WHERE state='ok' AND kind=?
                                ORDER BY end DESC,id DESC LIMIT 1""", (kind,)).fetchone()
            if row:
                latest.append(row)
                previous = db.execute("""SELECT * FROM runs WHERE state='ok' AND kind=? AND end<?
                                        ORDER BY end DESC,id DESC LIMIT 1""", (kind, row["start"])).fetchone()
                if previous:
                    latest.append(previous)
    def item(r):
        return dict(dict(r), charge=usd(r["charge"]), metrics=json.loads(r["metrics"] or "{}"))
    return {"runs": list(map(item, rows)), "latest": list(map(item, latest)), "used": usd(spend)}


def catalog():
    return {k: dict(label=v[0], group=v[1], vendors=v[2], skill=v[3], prompt=v[4],
                    schema=measurement.SCHEMAS[k]) for k, v in ROUTES.items()}


def state(slug):
    project, cfg = load(slug)
    info = history(project)
    routes = {}
    for k, r in cfg["routes"].items():
        vendor = r["provider"]
        routes[k] = dict(provider=vendor, price=usd(r.get("reserve", 0)), changed=r.get("changed", ""))
    return dict(info, project=slug, name=cfg.get("name", slug), domain=cfg.get("domain", ""),
                budget=usd(cfg.get("budget", 0)), routes=routes, brief=inside(project, "brief.md").read_text(),
                fields={k: cfg.get(k) for keys in FIELDS.values() for k in keys}, folder=str(project))


def validate(kind, cfg, args):
    query = args.get("query", "").strip()
    if ROUTES[kind][4] and (not query or len(query) > (10000 if kind == "volume" else 1000)):
        raise ValueError("Enter a query of the requested length.")
    if kind == "channels" and not cfg.get("ga4_property"):
        raise ValueError("Choose the project’s GA4 property in Integrations.")
    if kind in ("search", "ai_search") and not cfg.get("gsc_site"):
        raise ValueError("Choose a Search Console property in Integrations.")
    if kind == "volume":
        if not 1 <= len(providers.keywords(query)) <= 100 or not cfg.get("location_code") or not cfg.get("language_code"):
            raise ValueError("Set location, language and 1–100 keywords.")
    if kind == "visibility" and not (cfg.get("domain") and cfg.get("name")):
        raise ValueError("Set your project name and website before sampling answers.")
    if kind == "people":
        query = measurement.domain(query)
    if kind == "enrichment" and not re.fullmatch("[a-zA-Z0-9_-]{1,100}", query):
        raise ValueError("Choose a person ID from the decision maker results.")
    if kind == "verify":
        # Check the project's explicit local suppressions before sharing an address.
        from reports import read_csv
        folder, _ = load(cfg["project"])
        for name in ("contacts.csv", "suppression.csv"):
            f = inside(folder / "inputs", name)
            if f.exists():
                records = read_csv(f, "email suppressed" if name == "contacts.csv" else "email")
                if any(r["email"].casefold() == query.casefold() and r.get("suppressed", "1") != "0"
                       for r in records):
                    raise ValueError("This email is suppressed in the project. No request was made.")
    if kind == "verify" and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", query):
        raise ValueError("Enter one business email address.")
    if kind in ("verify", "enrichment") and args.get("cleared") is not True:
        raise ValueError("Confirm the list has been screened for exclusions and suppression.")
    return query


def invoke(slug, cfg, vendor, kind, query, args, start, end):
    if vendor == "gsc":
        return providers.gsc(slug, cfg.get("gsc_site"), start, end, ai=kind == "ai_search")
    if vendor == "ga4":
        return providers.ga4(slug, cfg.get("ga4_property"), start, end)
    if vendor == "dataforseo":
        return providers.volume(slug, cfg["location_code"], cfg["language_code"], query, True)
    if kind == "visibility":
        return providers.visibility(slug, query, cfg["name"], cfg["domain"])
    if kind == "research":
        return providers.research(slug, vendor, query)
    if vendor == "apollo":
        return providers.apollo(slug, kind, query, args.get("title", "").strip())
    if vendor == "mv":
        return providers.verify(slug, query)
    raise ValueError("Unsupported provider.")


def execute(slug, kind, args):
    project, cfg = load(slug)
    route = cfg["routes"].get(kind)
    if kind not in ROUTES or not route:
        raise ValueError("Enable this capability in Integrations.")
    vendor = route["provider"]
    if args.get("provider") == "csv" and "csv" in args:
        vendor, route = "csv", {"provider":"csv"}
    if args.get("provider") != vendor or vendor not in ("csv", *ROUTES[kind][2]):
        raise ValueError("Provider changed. Review your selection and try again.")
    start, end = args.get("start"), args.get("end")
    if vendor == "csv" or vendor in vault.GOOGLE:
        start, end = measurement.period(start, end)
    else:
        start = end = now()[:10]
    if vendor == "csv":
        rows = measurement.parse(kind, args["csv"])
        metrics = measurement.summary(kind, rows)
        meta = {"source": "CSV"}
    else:
        query = validate(kind, cfg, args)
        if not all(secrets_for(slug, vendor).values()):
            raise ValueError("Connect the project account first.")
    run = reserve(project, kind, route, cfg, start, end, args.get("approved") is True)
    try:
        if vendor != "csv":
            rows, meta = invoke(slug, cfg, vendor, kind, query, args, start, end)
            if vendor in PAID and meta.get("cost_usd") is not None:
                with ledger(project) as db:
                    db.execute("UPDATE runs SET charge=?, basis='reported' WHERE id=?",
                               (micros(meta["cost_usd"]), run))
            metrics = measurement.summary(kind, rows)
        filename = kind + "-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".csv"
        dest = inside(project / "inputs", filename)
        providers.save_export(dest, rows)
        meta.update(project=slug, provider=vendor, rows=len(rows), start=start, end=end, run=run)
        write(dest.with_suffix(".json"), encode(meta))
        # Prevent comparisons across properties, brands or different question panels.
        scope = [vendor, meta.get("site"), meta.get("property")]
        if kind == "visibility":
            scope.extend([cfg.get("name"), cfg.get("domain"),
                          sorted((r["engine"],r["prompt"]) for r in rows)])
        series = hashlib.sha256(encode(scope).encode()).hexdigest()
        with ledger(project) as db:
            db.execute("UPDATE runs SET state='ok',file=?,n=?,metrics=?,series=? WHERE id=?",
                       (filename, len(rows), encode(metrics), series, run))
        return {"file": filename, "id": run, "metrics": metrics}
    except Exception:
        with ledger(project) as db:
            db.execute("UPDATE runs SET state='failed' WHERE id=?", (run,))
        raise


def preview(slug, run_id):
    project, _ = load(slug)
    with ledger(project) as db:
        item = db.execute("SELECT file FROM runs WHERE id=? AND state='ok'", (run_id,)).fetchone()
    if not item:
        raise ValueError("No results for this project and run.")
    path = inside(project / "inputs", item[0])
    with path.open(newline="", encoding="utf-8") as f:
        import itertools
        return dict(rows=list(itertools.islice(csv.DictReader(f), 100)),
                    meta=json.loads(inside(project / "inputs", path.stem+".json").read_text()))
