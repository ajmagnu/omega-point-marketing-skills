"use strict";
const $ = s => document.querySelector(s);
const main = $("#main"), drawer = $("#drawer");
const token = location.hash.slice(1) || sessionStorage.getItem("op");
if (token) sessionStorage.setItem("op", token);
history.replaceState(null, "", "/");
let cfg, project, page = "Integrations", filter = "All", keyword = "", busy = false, timer;
const e = v => String(v ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;", "<":"&lt;", ">":"&gt;", '"':"&quot;", "'":"&#39;"}[c]));
const usd = n => "$" + Number(n).toLocaleString("en-US", {minimumFractionDigits:2, maximumFractionDigits:6});
const nice = n => n == null ? "—" : Number(n).toLocaleString("en-US", {maximumFractionDigits:2});
const paths = {
  Overview:"M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
  Integrations:"M4 3h6v6H4z M14 15h6v6h-6z M10 6h5q3 0 3 3v2 M14 18H9q-3 0-3-3v-2",
  Activity:"M2 12h5l4-9 4 18 3-9h4",
  Settings:"M3 7h4m5 0h9M3 17h10m5 0h3M7 4h5v6H7z M13 14h5v6h-5z",
  plus:"M12 5v14M5 12h14",close:"M6 6l12 12M18 6L6 18",arrow:"M9 6l6 6-6 6",
  start:"M6 4l13 8-13 8z", lock:"M5 10h14v11H5zM8 10V7a4 4 0 018 0v3",
  search:"M18 10a7 7 0 11-14 0 7 7 0 0114 0m-2 6 5 5",
  ai_search:"M12 2l2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5z",
  visibility:"M2 12Q12 -2 22 12Q12 26 2 12M15 12a3 3 0 11-6 0 3 3 0 016 0",
  channels:"M4 20V10M10 20V4M16 20v-7M22 20V7",
  volume:"M4 7h16M4 12h12M4 17h7",research:"M22 12a10 10 0 11-20 0 10 10 0 0120 0M2 12h20M12 2q-9 10 0 20 9-10 0-20",
  companies:"M3 21h18M5 21V3h10v18M15 10h5v11M8 7h3M8 11h3M8 15h3",
  people:"M14 7a4 4 0 11-8 0 4 4 0 018 0M3 21a7 7 0 0114 0M17 4a4 4 0 010 7m1 4q3 1 3 6",
  enrichment:"M8 8a4 4 0 108 0 4 4 0 10-8 0M4 21q2-9 10-6M19 14v7m-3.5-3.5h7",
  verify:"M12 2l8 3v6q0 7-8 11-8-4-8-11V5zM8 12l3 3 5-6",
  leads:"M3 4h18l-7 9v5l-4 2v-7z",
  outreach:"M3 5h18v14H3zM3 6l9 7 9-7"
};
const icon = id => `<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.75" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[id]}"/></svg>`;
const tile = k => `<span class="tile ${k}">${icon(k)}</span>`;
const button = (action,text,cls="secondary",id="") => `<button type="button" data-action="${action}" data-id="${e(id)}" class="${cls}">${text}</button>`;
const submit = text => `<button type="submit" class="primary">${text}</button>`;
const option = (id,label,v) => `<option value="${e(id)}" ${id===v?"selected":""}>${e(label)}</option>`;
const field = (name,label,value="",attr="required") => `<label>${e(label)}<input name="${name}" value="${e(value)}" ${attr}></label>`;
const label = k => cfg.catalog[k].label;
const provider = v => cfg.vendors[v]?.[0] || "Disabled";
const group = (title,body) => `<section class="group"><div class="title">${title}</div><div class="box">${body}</div></section>`;
const help = {
  search:"Top query and page rows, including Google AI results. Totals reflect the rows returned.",
  ai_search:"Google generative AI traffic by page. A subset of overall Search Console traffic. Available from May 18, 2026.",
  visibility:"One observed answer per row. Use 1 for yes and 0 for no. Compare the same prompts and engines. Exa samples one answer per run, with literal name matches and domain citations.",
  channels:"One property per snapshot. Key events can repeat within a session. Organic events use the Organic Search channel.",
  leads:"Deduplicate inquiries by source and campaign. Track confirmed qualification, meetings and wins for one intake cohort. Avoid summing with overlapping outreach outcomes.",
  outreach:"One row per campaign. Count unique prospects who reached each successive stage, grouped by first send date. Reply and meeting rates use delivered prospects.",
  volume:"One request for up to 100 keywords. The reserve covers the whole request.",
  research:"Up to ten sources, with excerpts when available.",
  companies:"Find up to 25 organizations by industry keyword.",
  people:"Find up to 25 people by company domain. Use the person ID for enrichment.",
  enrichment:"Look up one person by Apollo ID. Personal email and phone reveal are disabled.",
  verify:"Verify one approved work email. Free and role-based addresses stay on hold. No sends."
};
async function call(action, data={}) {
  const res = await fetch("/api", {method:"POST", headers:{"Content-Type":"application/json","X-Session":token || ""},
    body:JSON.stringify({action, project:project?.project, revision:project?.revision, ...data})});
  const body = await res.json();
  if (!res.ok) throw Error(body.error || "The request failed.");
  return body;
}
function toast(message) {
  clearTimeout(timer);
  $("#toast").textContent=message;
  $("#toast").hidden=false;
  timer=setTimeout(()=>$("#toast").hidden=true,5200);
}
function show(title,content,wide=false) {
  drawer.className=wide?"wide":"";
  drawer.innerHTML=`<div class="top between"><h2 id="dialogTitle">${e(title)}</h2><button aria-label="Close" data-action="close">${icon("close")}</button></div><div class="alert" role="alert"></div><div class="panel-body stack">${content}</div>`;
  if(!drawer.open) drawer.showModal();
  $(".panel-body").scrollTop=0;
}
async function guard(fn, el) {
  if (busy) return;
  busy=true;
  if(el) el.disabled=true;
  if($(".alert")) $(".alert").textContent="";
  try { await fn(); }
  catch(err) {
    if(drawer.open) $(".alert").textContent=err.message;
    else toast(err.message);
  } finally {
    busy=false;
    if(el) el.disabled=false;
  }
}
async function refresh(slug=project?.project) {
  const next=slug ? await call("state",{project:slug}) : null;
  project=next;
  if(project) sessionStorage.setItem("project",project.project);
  render();
}
function render() {
  const p=project;
  $("#rail").innerHTML=`<div class="brand"><span class="logo">Ω</span>Omega Point</div>
    ${p?`<div><div class="eyebrow">Project</div><div class="project"><select id="switch" aria-label="Select project">${cfg.projects.map(s=>option(s,s===p.project?p.name:s,p.project)).join("")}</select><button aria-label="Add project" title="Add project" data-action="add">${icon("plus")}</button></div></div>
    <nav>${["Overview","Integrations","Activity","Settings"].map(s=>button("page",icon(s)+s,s===page?"active":"",s)).join("")}</nav>
    <div class="rail-end"><button class="budget" data-action="page" data-id="Settings"><div class="between"><b>Monthly budget</b>${icon("arrow")}</div>
    <progress max="${p.budget || 1}" value="${p.used}"></progress><small>${p.budget || p.used ? usd(p.used)+" of "+usd(p.budget):"Paid calls off"}</small></button>
    <div class="mini center">${icon("lock")} Local workspace</div></div>`:""}`;
  if (!p) {
    main.innerHTML=`<div class="box empty"><h1>Start your first project</h1><p>Choose a set of workflows. Connect accounts when you need them.</p>${button("add","Create project","primary")}</div>`;
    return;
  }
  const sub={Overview:"Latest snapshots for your search and outreach work.", Integrations:"Choose where each workflow gets its data.", Activity:"Requests, imports and cost estimates in UTC.", Settings:"Manage this project’s identity, limits and brief."};
  main.innerHTML=`<header class="between"><div><div class="eyebrow">${e(p.name)}</div><h1>${page}</h1><p>${sub[page]}</p></div>${page==="Settings"?button("add",icon("plus")+" Add project"):button("run",icon("plus")+" New run","primary")}</header><div id="body"></div>`;
  if(page==="Integrations") integrations();
  if(page==="Activity") $("#body").innerHTML=`<div class="between"><b>Month to date · ${usd(p.used)}</b><small>Limit ${usd(p.budget)}</small></div><p>Includes reserves for unconfirmed charges. Latest 150 attempts.</p>`+activity(p.runs);
  if(page==="Overview") overview();
  if(page==="Settings") $("#body").innerHTML=settings(false);
}
function status(k) {
  const route=project.routes[k], v=route?.provider;
  if(!v) return ["Off",""];
  if(v==="csv") return ["Local",""];
  const last=project.runs.find(r=>r.kind===k && r.vendor===v && r.stamp>route.changed);
  if(last?.state==="failed") return ["Check run","bad"];
  if(last?.state==="ok") return ["Last run OK","ok"];
  if(cfg.paid.includes(v) && (!route.price || !project.budget)) return ["Budget off","warn"];
  return ["Untested","warn"];
}
function integrations() {
  $("#body").innerHTML=`<div class="toolrow"><div class="tabs">${["All","Local","Providers","Off"].map(f=>button("filter",f,filter===f?"active":"",f)).join("")}</div>
    <div class="filter">${icon("search")}<input id="filter" type="search" value="${e(keyword)}" placeholder="Find an integration" aria-label="Find an integration"></div></div><div id="groups"></div>`;
  rows();
}
function rows() {
  let html="";
  for(const section of ["Search & AI","Research","Outreach","Measurement"]) {
    const keys=Object.keys(cfg.catalog).filter(k=>{
      const c=cfg.catalog[k], v=project.routes[k]?.provider;
      return c.group===section && (filter==="All" || filter===(!v?"Off":v==="csv"?"Local":"Providers")) &&
        [c.label,section,provider(v),...c.vendors.map(provider)].join(" ").toLowerCase().includes(keyword.toLowerCase());
    });
    if(keys.length) html+=group(section+` <span class="count">${keys.length}</span>`, keys.map(k=>{
      const c=cfg.catalog[k], [state,cls]=status(k), v=project.routes[k]?.provider;
      const options=c.vendors.map(provider).join(" · ") || "CSV snapshot";
      return button("configure",`<span class="row-title">${tile(k)}<span>${label(k)}<small>${options}</small></span></span><span class="light source">${provider(v)}</span><span class="badge ${cls}">${state}</span>${icon("arrow")}`,"line",k);
    }).join(""));
  }
  $("#groups").innerHTML=html || `<div class="empty"><p>No matching integrations.</p>${button("reset","Show all")}</div>`;
}
function settings(create) {
  const p=create?{}:project;
  return `<form id="${create?"create":"settings"}" class="stack bodycopy">
    ${field("name","Project name",p.name,'required maxlength="100" placeholder="Company or product"')}
    ${create?field("slug","Project ID","","required pattern='[a-z][a-z0-9\\-]{0,62}' maxlength='63' placeholder='short-name'"):""}
    ${field("domain","Website",p.domain,'placeholder="example.com"')}
    ${create?`<label>Workflows<select name="preset"><option value="growth">Search, AI & outreach</option><option value="organic">Search & AI</option><option value="pipeline">Outreach</option><option value="custom">Import stack template…</option></select></label>
      <label id="stackLabel" hidden>Source template<input type="file" name="stackFile" accept=".json"></label>
      <div class="callout">Presets use local imports. Templates carry source choices only. All new projects start with a $0 budget. Account access, files and credentials stay with their original project.</div>`:
    `${field("budget","Monthly budget in USD",p.budget,'required type="number" min="0" step="0.000001"')}
    <p>Set to zero to block paid calls. Each call reserves your estimate before it starts. The ledger uses actual cost when supplied. Estimates cannot limit the vendor’s final bill.</p>
    <label>Project brief<textarea name="brief" rows="10">${e(p.brief)}</textarea></label>
    <div class="callout"><b>Private folder</b><br><code>${e(p.folder)}</code></div>`}
    <div class="actions">${submit(create?"Create project":"Save changes")}${create?"":button("stack","Export stack template")}
     </div>${create?"":"<small>Templates include only workflow and provider names. Credentials, account IDs, limits, the brief and results stay here.</small>"}</form>`;
}
function activity(runs) {
  if(!runs.length) return `<div class="box empty group"><h3>No activity yet</h3><p>Import a snapshot or run a connected provider.</p>${button("run","New run")}</div>`;
  return group("Recent activity",runs.map(r=>button("detail",`<span class="row-title">${tile(r.kind)}<span>${label(r.kind)} · ${provider(r.vendor)}<small>${e(r.stamp.slice(0,16).replace("T"," "))} UTC · ${r.n??0} rows</small></span></span><span class="mini">${usd(r.charge)} ${r.basis==="reserve"?"reserved":""}<span class="badge ${r.state==="ok"?"ok":"warn"}">${e(r.state)}</span></span>`,"between list-item",r.id)).join(""));
}
function overview() {
  const items=["search","ai_search","visibility","channels","outreach","leads"].filter(k=>project.routes[k]);
  $("#body").innerHTML=`<div class="grid">${items.map(k=>{
    const [a,b]=project.latest.filter(r=>r.kind===k);
    const compare=b && a.series && a.series===b.series && Date.parse(a.end)-Date.parse(a.start)===Date.parse(b.end)-Date.parse(b.start);
    return `<section class="box block stack"><div class="between"><div class="row-title">${tile(k)}<h3>${label(k)}</h3></div>${button("run",project.routes[k].provider==="csv"?"Import":"Run","secondary",k)}</div>
      ${a?`<small>${provider(a.vendor)} · ${a.start} — ${a.end}</small><div class="metrics">${Object.entries(a.metrics).map(([name,v])=>{
        const diff=compare && b.metrics[name]!=null && v!=null ? v-b.metrics[name] : null;
        return `<div class="metric"><small>${e(name)}</small><b>${nice(v)}</b>${diff!=null?`<small class="diff">${diff>0?"+":""}${nice(diff)}${name.endsWith("%")?" pp":""}</small>`:""}</div>`;
      }).join("")}</div>
      ${compare?`<small>Change from ${b.start} — ${b.end}. Check sample and account consistency.</small>`:""}
      <div class="actions">${button("detail","Inspect rows","secondary",a.id)}${button("job","Start a review","",k)}</div>`:
      `<p>${help[k]}</p><div class="actions">${button("configure","Choose source","secondary",k)}${button("job","Start a review","",k)}</div>`}
      </section>`;
  }).join("")}</div>${activity(project.runs.slice(0,4))}`;
}
const fieldNames={gsc_site:"Property (sc-domain:example.com or URL prefix)",ga4_property:"Numeric GA4 property ID",location_code:"Location code",language_code:"Language code"};
function configure(k) {
  const c=cfg.catalog[k], current=project.routes[k]?.provider || "off";
  show(c.label,`<div class="stack"><p>${help[k]}</p>
    <form class="stack" id="configure" data-kind="${k}">
      <label>Data source<select name="provider" id="vendor">${["off","csv",...c.vendors].map(v=>option(v,provider(v),current)).join("")}</select></label>
      <div class="stack" id="fields"></div>
      <div class="actions">${submit("Save source")}<span id="configuredRun"></span></div>
    </form>
    <div id="credentials"></div>
    <hr><div class="between"><small>Workflow · ${e(c.skill)}</small>${button("job","Prepare agent job","secondary",k)}</div></div>`);
  sourceFields(k,current);
}
function sourceFields(k,v) {
  const r=project.routes[k], paid=cfg.paid.includes(v), keys=cfg.vendors[v]?.[1] || [];
  const active=Object.keys(project.routes).filter(x=>project.routes[x].provider===v && x!==k);
  $("#fields").innerHTML=`${(cfg.fields[v] || []).map(f=>field(f,fieldNames[f],project.fields[f] || (f==="location_code"?2840:f==="language_code"?"en":""))).join("")}
    ${paid?`${field("price","USD reserve per request",r?.provider===v?r.price:0,'type="number" required min="0" step="0.000001"')}
    <small>Set a conservative cost for one lookup using your plan. A zero reserve blocks requests. ${v==="apollo"?"Include any credit cost.":""}</small>
    <div class="between callout"><span>Monthly budget · ${usd(project.budget)}</span>${button("page","Edit","secondary","Settings")}</div>`:""}
    ${v==="off"?'<p>Disable this workflow for this project. Saved results will remain in Activity.</p>':v==="csv"?`<div class="callout">Expected CSV columns<br><code>${e(cfg.catalog[k].schema.split(" ").join(","))}</code></div>`:
      `<div class="callout">Read only · No automatic retries or fallback.${active.length?` Shared account and property settings with ${active.map(label).join(", ")}.`:""}</div>`}`;
  $("#configuredRun").innerHTML=r && r.provider===v?button("run","Run saved source","secondary",k):"";
  if(v!==r?.provider) {
    $("#credentials").innerHTML=keys.length?'<p>Save this source to set up account access. No request will be made.</p>':"";
    return;
  }
  $("#credentials").innerHTML=keys.length?`<div class="stack"><hr><div class="between"><h3>${provider(v)} account</h3>${button("check","Check credentials","secondary",v)}</div>
    <div id="checkResult" class="light">Credentials apply only to ${e(project.name)}. Check locally before running a live request.</div>
    ${cfg.vault && ["ga4","gsc"].includes(v)?`<form id="oauth" class="stack" data-v="${v}"><label>Google desktop OAuth client JSON<input type="file" name="client" required accept=".json"></label>
      <small>Opens Google in a new tab for read-only access. Return here and refresh after authorizing. Save your source first.</small>
      <div>${submit("Connect with Google")}</div></form>`:""}
    ${cfg.vault?`<form id="store" class="stack" data-v="${v}" autocomplete="off">${keys.map(key=>field(key,key.endsWith("_TOKEN")?"Short-lived access token":key.replaceAll("_"," "),"",'type="password" autocomplete="new-password"')).join("")}
      <div>${submit("Save to "+cfg.vault)}</div></form>`:""}
    <div class="callout">Environment variables override saved credentials. Set them before launch.<br>${keys.map(key=>`<code>OP_${project.project.toUpperCase().replaceAll("-","_")}_${key}</code>`).join("<br>")}</div>
    <div>${button("forget","Disconnect provider","danger",v)}</div></div>`:"";
}
const day = days => new Date(Date.now()-days*86400000).toISOString().slice(0,10);
function run(k,offline=false) {
  const active=Object.keys(cfg.catalog).filter(x=>project.routes[x]);
  if(!active.length) return show("Enable a source",button("page","Open integrations","primary","Integrations"));
  k=k || active[0];
  const c=cfg.catalog[k], r=project.routes[k], v=offline?"csv":r.provider, local=v==="csv", paid=cfg.paid.includes(v);
  const dateFields=`<div class="two">${field("start","From",day(30),'type="date" required') }${field("end","Through",day(3),'type="date" required')}</div>`;
  show("New run",`<form class="stack" id="run" data-source="${v}" data-kind="${k}">
    <label>Workflow<select id="kind">${active.map(x=>option(x,label(x),k)).join("")}</select></label>
    <div class="between"><div class="row-title">${tile(k)}<div><b>${provider(v)}</b><div class="light">${e(project.name)}</div></div></div>${button("configure","Change source","secondary",k)}</div>
    <p>${help[k]}</p>
    ${local?"":button("offline","Use CSV for this run","secondary fit",k)}
    ${local?`<div class="callout"><b>Required columns</b><br><code>${c.schema.split(" ").join(",")}</code><div>${button("template","Download template","secondary",k)}</div></div>
      <label>UTF-8 CSV<input type="file" name="upload" accept=".csv,text/csv" required></label>
      ${dateFields}<small>Use a complete snapshot for this period. The latest import takes precedence in Overview. Files stay local.</small>`:
      `${(cfg.fields[v]||[]).map(f=>`<div class="callout">${fieldNames[f]}<br><b>${e(project.fields[f])}</b></div>`).join("")}
       ${c.prompt ? k==="volume"?`<label>${c.prompt}<textarea name="query" required></textarea></label>`:field("query",c.prompt):dateFields}
       ${k==="people"?field("title","Job title (optional)","",""):""}
       ${["verify","enrichment"].includes(k)?'<label class="check"><input type="checkbox" name="cleared" required>I confirmed this record is approved for lookup and clear of suppression lists.</label>':""}
       ${paid?`<div class="callout note">Reserve <b>${usd(r.price)}</b> for one request. ${usd(Math.max(0,project.budget-project.used))} remaining this month. The provider may charge a different amount.</div>
       <label class="check"><input type="checkbox" name="approved" required>I approve one paid request to ${provider(v)} with this input.</label>`:"" }
       <small>Only the inputs for this operation are sent directly to ${provider(v)}. No prospect messages will be sent.</small>`}
    <div class="actions">${paid && (!r.price || !project.budget || project.used+r.price>project.budget+1e-9) ? button("configure","Review budget and reserve","primary",k):submit(local?"Import snapshot":"Run with "+provider(v))}</div>
    <div id="progress" role="status"></div></form>`);
}
function job(k) {
  const skill=cfg.catalog[k].skill;
  show("Prepare agent job",`<form class="stack" id="job" data-kind="${k}"><div class="callout">${e(project.name)} · ${skill}</div>
    <label>Goal<textarea name="goal" required>Review ${label(k).toLowerCase()} for the latest period. Identify the highest-value next experiment, baseline and follow-up date. Use local inputs only. Drafts only.</textarea></label>
    <p>Save a job file for your agent. This does not launch a model or send anything.</p><div>${submit("Create job")}</div></form>`);
}
async function detail(id) {
  id=Number(id);
  const r=[...project.runs,...project.latest].find(x=>x.id===id);
  if(!r) throw Error("Run unavailable. Refresh the page.");
  if(r.state!=="ok") return show(label(r.kind),`<div class="stack"><p>${provider(r.vendor)} · ${e(r.state)}</p>
    <p>Check the provider’s activity before retrying. A reserved amount remains counted if the final charge is unknown.</p>
    <div>${button("configure","Review source","primary",r.kind)}</div></div>`);
  const {rows,meta}=await call("preview",{id});
  const keys=Object.keys(rows[0] || {});
  show(label(r.kind),`<div class="stack"><p>${provider(r.vendor)} · ${r.start} — ${r.end} · Showing ${rows.length} of ${r.n} rows</p>
    <div class="metrics">${Object.entries(r.metrics).map(([name,v])=>`<div class="metric"><small>${e(name)}</small><b>${nice(v)}</b></div>`).join("")}</div>
    <p>${help[r.kind]}</p>
    <div class="scroll"><table><thead><tr>${keys.map(key=>`<th>${e(key.replaceAll("_"," "))}</th>`).join("")}</tr></thead>
    <tbody>${rows.map(row=>`<tr>${keys.map(k=>`<td class="${row[k].length>22?"long":""}">${e(row[k])}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
    <div class="callout"><b>Saved snapshot</b><br><code>${e(project.folder)}/inputs/${e(r.file)}</code></div>
    <details><summary>Source details</summary><code>${e(JSON.stringify(meta,null,2))}</code></details>
    <div class="actions">${button("job","Prepare agent review","primary",r.kind)}${project.routes[r.kind]?button("run","New run","secondary",r.kind):""}</div></div>`,true);
}
async function act(action,id) {
  if(action==="close") drawer.close();
  if(action==="add") show("New project",settings(true));
  if(action==="page") { drawer.close(); page=id; keyword=""; filter="All"; render(); }
  if(action==="filter") { filter=id; integrations(); }
  if(action==="reset") { keyword=""; filter="All"; integrations(); }
  if(action==="configure") configure(id);
  if(action==="run") run(id);
  if(action==="offline") run(id,true);
  if(action==="job") job(id);
  if(action==="detail") await detail(id);
  if(action==="stack") {
    const sources=Object.fromEntries(Object.entries(project.routes).map(([k,r])=>[k,r.provider]));
    if(!Object.keys(sources).length) throw Error("Enable a workflow first.");
    const file=new Blob([JSON.stringify({version:1,sources},null,2)],{type:"application/json"});
    const a=document.createElement("a");
    a.href=URL.createObjectURL(file); a.download="marketing-stack.json"; a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),5000);
  }
  if(action==="template") {
    const file=new Blob([cfg.catalog[id].schema.split(" ").join(",")+"\n"],{type:"text/csv"});
    const a=document.createElement("a");
    a.href=URL.createObjectURL(file); a.download=id+".csv"; a.click();
    setTimeout(()=>URL.revokeObjectURL(a.href),5000);
  }
  if(action==="check") {
    const keys=await call("keys",{vendor:id});
    $("#checkResult").textContent=Object.entries(keys).map(([k,v])=>k+" · "+(v||"Missing")).join(" / ")+". Local check only. Run a lookup to verify provider access.";
  }
  if(action==="forget" && confirm(`Remove saved ${provider(id)} credentials from ${project.name} and reset all its related workflows to CSV? Environment variables must be removed separately.`)) {
    await call("forget",{vendor:id}); drawer.close(); await refresh(); toast("Disconnected");
  }
}
async function save(form) {
  const action=form.id, data=Object.fromEntries(new FormData(form)), k=form.dataset.kind;
  if(action==="create") {
    if(data.preset==="custom") {
      if(!data.stackFile?.size || data.stackFile.size>8000) throw Error("Choose a small source template.");
      data.stack=JSON.parse(await data.stackFile.text());
      data.preset="growth";
    }
    delete data.stackFile;
    await call(action,{...data,project:data.slug});
    cfg=await call("boot"); page="Integrations"; keyword=""; filter="All"; drawer.close();
    await refresh(data.slug); toast("Project created"); return;
  }
  if(action==="run") {
    if(data.upload) {
      if(data.upload.size>10000000) throw Error("Use a CSV under 10 MB.");
      data.csv=await data.upload.text(); delete data.upload;
    }
    $("#progress").textContent="Running…";
    try {
      const r=await call("run",{...data,kind:k,provider:form.dataset.source,approved:!!data.approved,cleared:!!data.cleared});
      await refresh(); await detail(r.id);
    } catch(err) {
      if($("#progress")) $("#progress").textContent="";
      if(form.elements.approved) form.elements.approved.checked=false;
      const updated=await call("state");
      if(updated.revision===project.revision) { project=updated; render(); }
      throw err;
    }
    return;
  }
  if(action==="job") {
    const res=await call(action,{goal:data.goal,skill:cfg.catalog[k].skill});
    return show("Job ready",`<div class="stack"><p>Open this file in your agent and ask it to carry out the job.</p><code>${e(res.path)}</code></div>`);
  }
  if(action==="oauth") {
    if(project.routes[$("#configure").dataset.kind]?.provider!==form.dataset.v) throw Error("Save the source above before signing in.");
    if(data.client.size>32000) throw Error("Choose a Google desktop OAuth JSON file.");
    const client=JSON.parse(await data.client.text());
    const {url}=await call("google",{vendor:form.dataset.v,client});
    show("Authorize Google",`<div class="stack"><p>Sign in with the account for ${e(project.name)}. After approval, return here and reload the panel.</p><a target="_blank" rel="noopener noreferrer" href="${e(url)}">Continue to Google ↗</a>${button("reload","Reload panel")}</div>`);
    return;
  }
  if(action==="configure" && !["csv","off"].includes(data.provider)) {
    await call(action,{...data,kind:k});
    await refresh();
    configure(k);
    $("#checkResult").textContent="Source saved. Check or add credentials, then run the saved source to verify access.";
    $("#credentials").scrollIntoView?.({block:"nearest"});
    return;
  }
  if(action==="store") {
    const values=Object.fromEntries(Object.entries(data).filter(([,v])=>v));
    if(project.routes[k || $("#configure").dataset.kind]?.provider!==form.dataset.v) throw Error("Save the source above before storing credentials.");
    await call("store",{vendor:form.dataset.v,values});
    form.reset(); await refresh();
    $("#checkResult").textContent="Credential saved for this project. Use Run saved source to test access.";
    return;
  }
  await call(action,{...data,kind:k}); drawer.close(); await refresh(); toast("Changes saved");
}
document.addEventListener("click",ev=>{
  const btn=ev.target.closest("[data-action]");
  if(!btn) return;
  if(btn.dataset.action==="reload") return location.reload();
  guard(()=>act(btn.dataset.action,btn.dataset.id),btn);
});
document.addEventListener("input",({target:t})=>{
  if(t.id==="filter") {keyword=t.value; rows();}
  if(t.form?.id==="create" && t.name==="slug") t.dataset.edited="1";
  if(t.form?.id==="create" && t.name==="name" && !t.form.elements.slug.dataset.edited) {
    t.form.elements.slug.value=t.value.toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g,"").replace(/[^a-z0-9]+/g,"-").replace(/^-|-$/g,"").slice(0,63);
  }
});
document.addEventListener("change",({target:t})=>{
  if(t.id==="switch") guard(async()=>{filter="All";keyword="";await refresh(t.value);},t);
  if(t.name==="preset") $("#stackLabel").hidden=t.value!=="custom";
  if(t.id==="vendor") sourceFields(t.form.dataset.kind,t.value);
  if(t.id==="kind") run(t.value);
});
document.addEventListener("submit",ev=>{
  ev.preventDefault(); guard(()=>save(ev.target),ev.submitter);
});
drawer.addEventListener("cancel",ev=>{if(busy) ev.preventDefault();});
drawer.addEventListener("close",()=>{if(!drawer.open) drawer.replaceChildren();});
guard(async()=>{
  cfg=await call("boot");
  const last=sessionStorage.getItem("project");
  await refresh(cfg.projects.includes(last)?last:cfg.projects.includes("omega-point")?"omega-point":cfg.projects[0]);
}).then(()=>{if(!cfg) main.textContent="Use the private link printed by the launcher to reopen this session.";});
