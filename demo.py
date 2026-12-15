"""Run every offline report with fictional data in a new disposable directory."""
import json
import os
from pathlib import Path
import tempfile

import ops


SAMPLES = {
    "channels.csv": "channel,sessions,engaged_sessions,key_events\nOrganic Search,180,90,11\nEmail,20,12,2\n",
    "ads.csv": "campaign,search_term,cost,clicks,conversions,value\nTest,product demo,120,40,3,600\nTest,free course,90,45,0,0\n",
    "search.csv": "query,page,impressions,clicks,position\nproduct guide,https://example.org/guide,1800,45,8.1\n",
    "contacts.csv": "email,suppressed,status\none@example.org,0,verified\nONE@example.org,1,unknown\ntwo@example.org,0,unknown\n",
    "visibility.csv": "engine,prompt,mentioned,cited\nSample,How to choose,1,0\nSample,Where to start,0,0\n",
    "gaps.csv": "persona,theme,kind,source_id,strength\nOwner,Time,buyer,b1,3\nOwner,Time,buyer,b2,2\nOwner,Cost,ad,a1,3\n",
    "accounts.json": json.dumps({"icp": {"industries": ["software"], "exclude": ["agency"]},
        "as_of": "2026-11-30", "accounts": [
            {"company": {"name": "Sample", "industry": "software"}, "signals": [
                {"type": "hiring", "occurred_at": "2026-10-31"}]},
            {"company": {"name": "Sample Agency", "industry": "software"}}]})
}


def run():
    ops.main(["init", "demo"])
    project, _ = ops.workspace("demo")
    for name, content in SAMPLES.items():
        (project / "inputs" / name).write_text(content)
        ops.main(["run", "demo", Path(name).stem])
    return project


if __name__ == "__main__":
    os.umask(0o077)
    os.environ["OP_HOME"] = tempfile.mkdtemp(prefix="omega-demo-")
    run()
