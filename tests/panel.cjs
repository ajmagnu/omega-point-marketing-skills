const {JSDOM}=require('jsdom');
const {readFileSync,mkdtempSync}=require('fs');
const {spawnSync}=require('child_process');
const assert=require('node:assert/strict');
const folder=mkdtempSync(require('path').join(require('os').tmpdir(),'testpanel-'));
const env={PATH:process.env.PATH,OP_VAULT:'env',OP_HOME:folder};
const {window:w}=new JSDOM(readFileSync('panel/index.html','utf8'),{url:'http://127.0.0.1:12345/#session',runScripts:'outside-only'});
const $=s=>w.document.querySelector(s);
const requests=[];
w.HTMLDialogElement.prototype.showModal=function(){this.open=true};
w.HTMLDialogElement.prototype.close=function(){this.open=false;this.dispatchEvent(new w.Event("close"))};
w.confirm=()=>true;
w.fetch=async (url,args)=>{
 const body=JSON.parse(args.body);
 requests.push(body.action);
 const r=spawnSync('python3',['-c','import json,sys,panel,integrations; print(integrations.encode(panel.dispatch(json.load(sys.stdin),"http://127.0.0.1:12345")))'],{env,encoding:'utf8',input:args.body});
 if(r.status) throw Error(r.stderr);
 return {ok:true,json:async()=>JSON.parse(r.stdout)};
};
const tick=()=>new Promise(resolve=>setTimeout(resolve,1));
const check=()=>{if($('.alert')?.textContent)throw Error($('.alert').textContent);if(!$('#toast').hidden && $('#toast').textContent.includes("Error"))throw Error($('#toast').textContent);};
async function click(s){assert($(s),s);$(s).click();await tick();check()}
async function change(s,v){$(s).value=v;$(s).dispatchEvent(new w.Event("change",{bubbles:true}));await tick();check()}
async function add(name,preset){
 await click('[data-action=add]');
 let el=$('#create [name=name]');el.value=name;el.dispatchEvent(new w.Event('input',{bubbles:true}));
 $('#create [name=domain]').value='example.org';
 $('#create [name=preset]').value=preset;
 await click('#create [type=submit]');
 assert.equal($('#switch').selectedOptions[0].textContent,name)
}
(async()=>{
 w.eval(readFileSync('panel/app.js','utf8'));await tick();
 await add("Sample One","growth");
 assert.equal(w.document.querySelectorAll(".line").length,12);
 await click('[data-id=research]');
 await change('#vendor','tavily');
 $('#fields [name=price]').value=".1";
 await click('#configure [type=submit]');
 await click('[data-action=check]');
 assert.match($('#checkResult').textContent,/Missing/);
 await click('[data-action=close]');
 assert.match($('[data-id=research]').textContent,/Budget off/);
 await click('[data-id=Settings]');
 $('#settings [name=budget]').value=10;
 await click('#settings [type=submit]');
 await click('[data-id=Integrations]');
 assert.match($('[data-id=research]').textContent,/Untested/);
 await click('[data-action=run]');
 await change('#kind','outreach');
 const csv="campaign,sent,delivered,replies,positive,meetings,won\n<img onerror=oops>,100,99,21,10,6,3";
 const FormData=w.FormData;
 w.FormData=class extends FormData{constructor(form){super(form);if(form.id==='run')this.delete('upload')} *[Symbol.iterator](){yield* super.entries();yield ['upload',{size:csv.length,text:async()=>csv}]}};
 $('#run [name=upload]').required=false;
 await click('#run [type=submit]');w.FormData=FormData;
 assert.match($('table').textContent,/onerror/);assert.equal($('table img'),null);
 await click('[data-action=close]');await click('[data-id=Overview]');
 assert.match($('#body').textContent,/Meetings6/);
 await click('[data-action=job][data-id=outreach]');await click('#job [type=submit]');
 assert.match($('dialog code').textContent,/job.md/);
 await click('[data-action=close]');
 await add('Example Two','organic');
 assert.equal(Array.from(w.document.querySelectorAll('.line .badge')).filter(el=>el.textContent==='Local').length,7);
 await click('[data-id=Activity]');
 assert.match($('#body').textContent,/No activity yet/);
 await change('#switch','sample-one');assert.match($('#body').textContent,/Campaign outcomes/);
 console.log("Panel smoke passed",requests.join(" "));
 w.close();
})().catch(err=>{console.error(err,$('.alert')?.textContent,$('#toast').textContent,requests);w.close();process.exitCode=1}).finally(()=>require('fs').rmSync(folder,{recursive:true,force:true}));
