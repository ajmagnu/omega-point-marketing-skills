# Omega Point Marketing Skills

A local-first fork for doing marketing work across your own projects and client engagements. One toolkit, one private workspace per engagement. No Graphed login, CLI, tool router, hosting, warehouse or credits.

**What runs here** — 22 agent playbooks, seven executable reports, three optional direct data connections, and local media utilities. The default path uses files. Your agent or model still runs wherever you configure it. Review its data policy before opening sensitive inputs.

## Try it in a minute

Use Python 3.9+ and Node.js 18+ for the complete demo. Neither needs package installation for the reports.

```sh
git clone https://github.com/ajmagnu/omega-point-marketing-skills.git
cd omega-point-marketing-skills
python3 demo.py
python3 -m unittest -v
```

Open any of the seven printed HTML paths. The demo creates a fresh temporary workspace with fictional inputs. Each report also has a JSON file. Decimal values are serialized as strings to retain precision.

## Start a project

```sh
python3 ops.py init my-product
python3 ops.py init client-a
python3 ops.py status client-a
```

Fill in the brief.md in the printed folder and add normalized exports to its inputs directory. Every engagement command requires the project slug. Reports go in timestamped outputs folders. Nothing is uploaded by the report commands.

```sh
python3 ops.py run client-a ads
python3 ops.py run client-a search --file january.csv
```

Use one slug per engagement, including separate projects for the same client. By default, files live under `~/.omega-point/marketing/<slug>/`. For a different location set OP_HOME to an absolute private directory outside this repository. The CLI checks project identity and rejects traversal and linked input files. This is folder separation within one OS account. Use separate OS accounts or isolated environments for stronger access control. Never commit client data, drafts, personal information or credentials to this public fork.

## Use with an agent

Start a job from the checkout. Use a short generic goal so private details stay out of shell history.

```sh
python3 ops.py list
python3 ops.py start client-a ai-marketing-agent --goal "Plan the first two weeks of growth work"
```

Open the printed `job.md` in Codex or Claude Code and ask the agent to carry it out. It points to the selected workflow, project brief, inputs and a new output directory. The command prepares the job locally. It never contacts a model. Use a fresh agent session for each client and give it access only to the toolkit and that client's folder.

You can also reference a workflow directly in the checkout.


> Use skills/google-ads/SKILL.md for project client-a. Read its brief and ads.csv. Check spend against the qualified lead target, produce the local report and propose five changes for review. Stay offline.

To install selected playbooks in a different project with the optional skills CLI, run this **in the destination project**.

```sh
npx skills add ajmagnu/omega-point-marketing-skills --skill seo google-ads tam-map
```

A playbook-only installation includes its bundled helpers. Keep a full checkout for ops.py and run that command from the checkout. Plugin manifests for Claude Code and Codex are also included. Use the Omega Point source when installing or updating. If another collection supplies the same skill names, select the intended source explicitly.

## Export formats

Use UTF-8 CSV, headers, one currency and one measurement window. Normalize vendor columns to the names below. Avoid totals mixed with detail rows. Never run raw exports containing untrusted values as spreadsheet formulas.

| Run name | File and columns | Decision |
| --- | --- | --- |
| channels | channels.csv — channel, sessions, engaged_sessions, key_events | Compare traffic mix, engagement and key events per 100 sessions across channels. |
| ads | ads.csv — campaign, cost, clicks, conversions. Optional search_term and value | Spend, CPC, CPA, conversion rate, ROAS and spend without conversions. Use currency units. |
| search | search.csv — query, page, impressions, clicks, position | Examine visible queries in positions 4–15 by impressions. |
| visibility | visibility.csv — engine, prompt, mentioned, cited | Share of observed answers mentioning or linking to the brand. Use 0 or 1 for flags. |
| gaps | gaps.csv — persona, theme, kind, source_id, strength | Compare buyer pain and competitor coverage. Use buyer or ad and strength 1–3. Include both populations. |
| contacts | contacts.csv — email, suppressed, status | Opt-outs win across duplicates. Use 0 or 1 for suppression. Only previously verified records can enter review. No email verification or sending occurs. |
| accounts | accounts.json — see the [example](skills/tam-map/SKILL.md) | Rank fit and recent signals as of an explicit date. Requires Node. |

[demo.py](demo.py) has sample inputs for every report. Empty or invalid exports stop the run. Review output before sharing, particularly contact data. The HTML reports have no external assets or scripts.

## Optional direct reads

All providers are disabled initially. Edit only the selected workspace's project.json. Keep its project value intact. Add provider names to the enabled array only for services approved for this project. Store secrets through environment variables supplied by a password manager or shell session. Never paste secrets into an agent chat or project files. Variable names include the uppercase slug with hyphens converted to underscores.

### Google Analytics 4

For client-a, add `"ga4"` to the enabled array and set `ga4_property` to the numeric property ID. Supply a short-lived, read-only Analytics OAuth token in `OP_CLIENT_A_GA4_TOKEN`. This sends the property ID, dates and requested fields directly to the [Analytics Data API](https://developers.google.com/analytics/devguides/reporting/data/v1/rest/v1beta/properties/runReport).

```sh
python3 ops.py pull client-a ga4 --start 2026-10-01 --end 2026-10-31
python3 ops.py run client-a channels --file channels-TIMESTAMP.csv
```

Replace the filename with the printed CSV basename. The request groups sessions, engaged sessions and key events by [session default channel group](https://developers.google.com/analytics/devguides/reporting/data/v1/api-schema). Check the companion JSON for property timezone, sampling, thresholding and data loss. Key events may occur more than once in a session. For offline use, provide the four columns in `inputs/channels.csv` and run `python3 ops.py run client-a channels`.

### Google Search Console

For client-a set enabled to `["gsc"]` and gsc_site to the exact property such as `sc-domain:example.org`. Supply OP_CLIENT_A_GSC_TOKEN with a short-lived OAuth access token for that property, preferably read-only. The toolkit does not manage OAuth or refresh tokens.

```sh
python3 ops.py pull client-a gsc --start 2026-10-01 --end 2026-10-31
```

This fetches up to 25,000 top query/page rows in one [Search Analytics request](https://developers.google.com/webmaster-tools/v1/searchanalytics/query). It is a sample of reported queries. Use the printed CSV basename with `run client-a search --file`.

### DataForSEO keyword volume

Set enabled to `["volume"]` or `["gsc", "volume"]`. Set location_code and language_code for the target market, for example 2840 and en for US English. Supply OP_CLIENT_A_DFS_LOGIN and OP_CLIENT_A_DFS_PASSWORD using the vendor's API credentials. Put up to 100 distinct approved terms in inputs/keywords.txt, one per line.

Review terms, client permission and current vendor pricing first. The following command sends the terms directly to [DataForSEO](https://docs.dataforseo.com/v3/keywords_data/google_ads/search_volume/live/) and can incur a charge.

```sh
python3 ops.py pull client-a volume --allow-paid
```

All pulls save a dated CSV and JSON metadata under inputs. Volume is research material for the seo playbook. Check provider activity after timeouts before retrying. The toolkit has no shared key fallback, background sync, auto-retry or automatic deployment.

## Playbook directory

- [Rank target accounts](skills/tam-map/SKILL.md)
- [Build an editorial search plan](skills/seo/SKILL.md)
- [Audit search performance](skills/ai-seo-tool/SKILL.md)
- [Measure answer visibility](skills/ai-search/SKILL.md)
- [Review paid search](skills/google-ads/SKILL.md)
- [Build a decision dashboard](skills/analytics-dashboard/SKILL.md)
- [Find gaps in competitor ads](skills/ad-spy/SKILL.md)
- [Enrich a lead list](skills/enrichment-tables/SKILL.md)
- [Qualify social engagement](skills/enrich-linkedin-engagers/SKILL.md)
- [Track post engagement](skills/post-engagers/SKILL.md)
- [Draft outreach and handle replies](skills/outbound/SKILL.md)
- [Review relationships and pipeline](skills/ai-crm/SKILL.md)
- [Coordinate a marketing engagement](skills/ai-marketing-agent/SKILL.md)
- [Record a workflow issue](skills/feedback/SKILL.md)
- [Create static ads](skills/static-ads/SKILL.md)
- [Produce creative variants](skills/ai-ad-studio/SKILL.md)
- [Produce a talking-head ad](skills/ugc-video/SKILL.md)
- [Manage a presenter video batch](skills/ugc-studio/SKILL.md)
- [Turn a post into motion](skills/post-to-video/SKILL.md)
- [Edit a narrated short](skills/ai-story-shorts/SKILL.md)
- [Edit by transcript](skills/ai-video-editor/SKILL.md)
- [Design motion with Tesseract](skills/tesseract-motion/SKILL.md)

## Scope and provenance

This edition replaces the managed apps with agent instructions, local utilities and export-based analysis. It does not reproduce hosted dashboards, always-on workers, automatic CRM sync, live campaign changes, inbox sending, email discovery or hosted image and video generation. For those functions use separately approved tools or supply exports. External services and your agent may have their own costs.

The short editor needs FFmpeg, ffprobe, Pillow and NumPy. Beat analysis needs FFmpeg and NumPy. Tesseract is an optional third-party motion editor with its own [telemetry settings](skills/tesseract-motion/references/telemetry.md). Check those before use. No media renderer is installed automatically.

Derived from [Graphed Inc. marketing-skills at fc5d781](https://github.com/ajmagnu/omega-point-marketing-skills/tree/fc5d781e1fd65f722b528b00a1a301968de4fadf) under the [MIT license](LICENSE). The original managed implementation is preserved in Git history. The default checkout includes adapted scoring, transcript, narration, beat analysis, local editing and Tesseract resources. Review upstream changes selectively. A wholesale sync can reintroduce managed dependencies.
