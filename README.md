# Omega Point Marketing Skills

A local-first fork for doing marketing work across your own projects and client engagements. One toolkit, one private workspace per engagement. No Graphed login, CLI, tool router, hosting, warehouse or credits.

Run 22 playbooks, manage 12 workflows and connect seven services from one local panel. Your agent runs wherever you configure it. Review the agent’s data policy before opening sensitive inputs.

## Start in the panel

The local panel runs on Python 3.9+ with no package install. The account-ranking helper also needs Node 18+. Use a full checkout for the panel.

```sh
git clone https://github.com/ajmagnu/omega-point-marketing-skills.git
cd omega-point-marketing-skills
python3 ops.py panel
```

On macOS you can double-click **Launch.command**. Keep the terminal open. The browser uses a temporary private link on 127.0.0.1. Keep that link private. Stop with Ctrl+C. Use `--no-open` to print the link without opening a tab. There is no hosted service or background scheduler.

1. **Create a project.** Give it a name and website. Pick Search & AI, Outreach, or both. Each preset starts with CSV imports and a zero budget. Use one ID per engagement.
2. **Choose a source.** Select a row under Integrations, choose the provider, set the account parameters and save. Check credentials locally, then run the saved source for a real test. Only a completed provider request earns a successful run status.
3. **Record a baseline.** New run offers a CSV template for each workflow. If a provider is selected, you can still use CSV for one run. The source choice persists.
4. **Review results.** Overview shows the most recent snapshot by period end. A replacement for the same period supersedes the earlier result in Overview. Activity keeps both. Inspect the first 100 rows, locate the full file, or prepare a job for an agent.
5. **Reuse the setup.** Settings → Export stack template downloads only enabled workflow names and provider choices. In a new project choose Import stack template. Supply new credentials, properties, cost reserves, market settings and budget. No inherited client details or access.

A stack template is portable across machines. To move an existing engagement, stop the panel, copy the whole private project directory securely, then reconnect the accounts. Re-create job files that reference old absolute paths. A project directory is a file boundary within your own OS account. Use separate OS accounts or environments when clients need stronger isolation.

## What to measure

| Workflow | Data source | Interpretation |
| --- | --- | --- |
| Search performance | Search Console or CSV | Clicks, impressions and CTR from up to 25,000 top query/page rows. Compare with property totals for coverage. |
| Google AI traffic | Search Console or CSV | Generative AI search clicks by page. These also count toward overall search. Never add the two series together. |
| Answer visibility | Exa Answer or CSV | Name matches and owned-domain citations. One Exa request samples one question. Inspect the saved answer and URLs. For a multi-question benchmark, import one complete CSV snapshot per period. |
| Channel outcomes | GA4 or CSV | Sessions, key events and organic search key events. Confirm which events represent real conversions. |
| Campaign outcomes | CSV | Count distinct prospects at successive stages by first-send cohort. Human replies and meetings use delivered prospects as denominator. |
| Qualified inquiries | CSV | Count inquiries, qualified inquiries, meetings and wins by acquisition source and campaign. Reconcile against lead records. Avoid adding overlapping outreach outcomes. |

Start with two complete, nonoverlapping windows. The panel shows changes against the last preceding snapshot only for equal-length periods and matching sources. Connected properties and answer question sets must match. Check CSV account identity, cohort maturity, language and definitions yourself. A dash means missing or undefined. Rate changes are percentage points. One observation from an answer API describes that sample only.

Use a fixed campaign ID for outreach and landing page tags. Keep addresses and names out of tracking URLs. Refresh the same send cohort after the response window. Retain unknown attribution when there is no reliable link.

## Optional connections and cost controls

The panel uses the project’s OS credentials or explicit environment variables. Each provider account is shared by the selected capabilities **within one project**. Search Console’s two workflows share a property. To use two accounts for one vendor, create separate projects. Disconnect switches related workflows to CSV and removes local vault entries. Remove environment variables in the shell and revoke remote grants with the vendor separately.

macOS uses Keychain directly. Windows and Linux can use the optional Python `keyring` package with Windows Credential Locker, Secret Service or KWallet. Other systems can supply environment variables. Set `OP_VAULT=env` to force environment-only mode. Variable names start with the project ID in uppercase with hyphens changed to underscores, such as `OP_CLIENT_A_EXA_KEY`. Keep secret values out of briefs, templates, shell history and Git.

| Capability | Service | Variable suffix or setup |
| --- | --- | --- |
| Search and Google AI | [Search Console](https://developers.google.com/webmaster-tools/v1/searchanalytics/query) | GSC_TOKEN or Google sign-in. Set the verified property, such as sc-domain:example.org. |
| Channels | [Google Analytics](https://developers.google.com/analytics/devguides/reporting/data/v1/rest/v1beta/properties/runReport) | GA4_TOKEN or Google sign-in. Use the numeric property ID, separate from the G- measurement ID. |
| Keyword volume | [DataForSEO](https://docs.dataforseo.com/v3/keywords_data/google_ads/search_volume/live/) | DFS_LOGIN and DFS_PASSWORD. Choose market and language. US English defaults to 2840 and en. |
| Research | [Exa](https://exa.ai/docs/reference/search) or [Tavily](https://docs.tavily.com/documentation/api-reference/endpoint/search) | EXA_KEY or TAVILY_KEY. Up to ten source links with excerpts. |
| Answer visibility | [Exa Answer](https://exa.ai/docs/reference/answer) | EXA_KEY. Set the project name to the brand to match and use its primary domain. |
| Companies, people, enrichment | [Apollo](https://docs.apollo.io/reference/organization-search) | APOLLO_KEY with endpoint access. Search by keyword, then domain and optional title, then use the returned person ID. One page of up to 25 results or one contact lookup per run. |
| Email verification | [MillionVerifier](https://developer.millionverifier.com/) | MV_KEY. Single business email only. The vendor receives that address and API key as HTTPS query parameters. Avoid URL-logging proxies. |

For Google, enable the applicable APIs in your Google Cloud project, configure consent, and download a [Desktop OAuth client](https://developers.google.com/identity/protocols/oauth2/native-app) JSON file outside this checkout. Save the source and open Connect with Google. Authorize the right account and reload the panel. The loopback flow requests only the relevant read scope, checks state and uses PKCE. Refresh credentials stay in the OS vault. A supplied access token takes precedence and must be replaced after expiry. Existing projects with legacy enabled lists still accept their original explicit selections until saved.

Paid services require a project monthly budget, a per-request USD estimate and approval on every request. Include subscription credit value in the estimate when appropriate. The SQLite ledger reserves the amount transactionally before making a request. When a provider returns a dollar cost, that replaces the estimate. Pending or failed attempts retain estimates when the charge is unknown. These estimates gate new requests and cannot cap the provider bill. Use vendor limits as well. Monthly accounting resets at 00:00 UTC on the first day. No automatic retries or cross-provider fallback.

Keep a current inputs/suppression.csv with an email column and/or inputs/contacts.csv with email and suppressed (0 or 1). Suppressed addresses in those files block direct verification before spending. Review exclusions before enriching a person ID and again after obtaining the address. Delivery status alone never authorizes contact. No sending, CRM writes or publishing are built into the panel.

## Command line

```sh
python3 ops.py init client-a --name "Example Co" --domain example.org --preset growth
python3 ops.py status client-a
# Put a normalized file under this project's inputs before importing
python3 ops.py import client-a outreach --file cohort.csv --start 2026-10-01 --end 2026-10-31
python3 ops.py history client-a
# After connecting Google in the panel
python3 ops.py fetch client-a ai_search --provider gsc --start 2026-10-01 --end 2026-10-31
python3 ops.py pull client-a ga4 --start 2026-10-01 --end 2026-10-31
```

The default home is `~/.omega-point/marketing/<slug>/`. Set OP_HOME to an absolute private path outside this checkout to change it. The panel, import, fetch and pull commands record snapshots under inputs with JSON metadata. Use the same OP_HOME in the shell and panel. The separate run command generates an offline HTML and JSON report from any matching project input and leaves the ledger unchanged.

```sh
python3 ops.py run client-a outreach --file cohort.csv
python3 ops.py run client-a search --file january.csv
```

For a paid fetch supply the configured provider, query and --allow-paid only after approval. Enrichment and verification also require --cleared. Use the panel for private queries to keep them out of shell history. The legacy volume pull reads inputs/keywords.txt. All use the same budget checks.

## Local verification

```sh
python3 -m unittest -v
python3 demo.py
```

The demo prints seven standalone HTML reports using temporary fictional data. The separate interface smoke test uses Node 22+ and jsdom, which can be installed outside this repository.

```sh
deps=$(mktemp -d)
npm install --prefix "$deps" jsdom
NODE_PATH="$deps/node_modules" node tests/panel.cjs
```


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
| ai_search | ai_search.csv — page, impressions, clicks | Review AI search traffic by page. |
| outreach | outreach.csv — campaign, sent, delivered, replies, positive, meetings, won | Measure prospect progression and reply rates. |
| leads | leads.csv — source, campaign, inquiries, qualified, meetings, won | Measure qualified demand. |
| ads | ads.csv — campaign, cost, clicks, conversions. Optional search_term and value | Spend, CPC, CPA, conversion rate, ROAS and spend without conversions. Use currency units. |
| search | search.csv — query, page, impressions, clicks, position | Examine visible queries in positions 4–15 by impressions. |
| visibility | visibility.csv — engine, prompt, mentioned, cited | Share of observed answers mentioning or linking to the brand. Use 0 or 1 for flags. |
| gaps | gaps.csv — persona, theme, kind, source_id, strength | Compare buyer pain and competitor coverage. Use buyer or ad and strength 1–3. Include both populations. |
| contacts | contacts.csv — email, suppressed, status | Opt-outs win across duplicates. Use 0 or 1 for suppression. Only previously verified records can enter review. This offline report does not call a verification service or send messages. |
| accounts | accounts.json — see the [example](skills/tam-map/SKILL.md) | Rank fit and recent signals as of an explicit date. Requires Node. |

[demo.py](demo.py) has sample inputs for seven reports. Empty or invalid exports stop the run. Review output before sharing, particularly contact data. The HTML reports have no external assets or scripts.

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
