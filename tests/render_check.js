// Renders every tab of a self-contained dashboard file (default: docs/index.html) in a Node VM.
//   node tests/render_check.js [file.html]

const fs=require('fs'), vm=require('vm');
const isDemo = !process.argv[2];
const html=fs.readFileSync(process.argv[2] || require('path').join(__dirname,'..','docs','index.html'),'utf8');
const blocks=[...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
const els={}; const mk=id=>els[id]||(els[id]={id,innerHTML:'',textContent:'',value:'',style:{},dataset:{},addEventListener(){},className:'',classList:{toggle(){},add(){},remove(){}}});
const document={getElementById:mk, querySelectorAll:()=>[], querySelector:()=>null};
const ctx={document, window:{}, console, fetch:()=>new Promise(()=>{}), Intl, Date, Math, JSON, setTimeout, clearTimeout, Promise, navigator:{}};
vm.createContext(ctx); for(const b of blocks) vm.runInContext(b, ctx);
let fails=0; const ok=(c,m)=>{ if(!c){fails++; console.log('FAIL',m);} };
vm.runInContext(`DATA = window.__DATA__;`, ctx);
for (const t of ['overview','context','agents','projects','models','history','sessions','skills']) {
  vm.runInContext(`TAB='${t}'; render();`, ctx);
  const h=mk('main').innerHTML;
  ok(h.length>200,'tab '+t+' '+h.length);
  ok(!/undefined|NaN/.test(h), 'tab '+t+' undefined/NaN');
  if(t==='overview' && isDemo) ok(h.includes('€'),'cost shown');
  if(t==='context') ok(h.includes('Zuletzt aktive Session') && h.includes('80.000'),'context');
  if(t==='models' && isDemo) ok((h.match(/class="price"/g)||[]).length===4,'price inputs');
  if(t==='projects' && isDemo) ok(h.includes('Website Relaunch'),'projects');
  if(t==='history') ok(h.includes('chart'),'chart');
  if(t==='skills' && isDemo) ok(h.includes('demo-profile') && h.includes('demo-skill') && h.includes('<svg'),'skills demo');
}
// ---- Glossar-/Tooltip-Prüfung ----
const G=vm.runInContext('GLOSSARY', ctx);
const keys=Object.keys(G||{});
ok(keys.length>=40,'glossary size '+keys.length);
for(const k of keys){
  const g=G[k];
  ok(Array.isArray(g) && g[0] && g[1] && g[1].length>=25, 'glossary entry '+k);
}
const used=[...html.matchAll(/\bT\('([^']+)'/g)].map(m=>m[1]);
for(const k of new Set(used)) ok(keys.includes(k),'missing glossary key '+k);
for (const t of ['overview','context','agents','projects','models','history','sessions','skills']) {
  vm.runInContext(`TAB='${t}'; render();`, ctx);
  const h=mk('main').innerHTML;
  const tips=[...h.matchAll(/data-tip-key="([^"]+)"/g)].map(m=>m[1]);
  ok(tips.length>=3,'tab '+t+' tips '+tips.length);
  for(const k of tips) ok(keys.includes(k),'tab '+t+' unknown tip key '+k);
}
// Einzelner Messpunkt in skills.history darf keine undefined/NaN-Werte erzeugen
const onePoint=vm.runInContext(`(() => { const d = JSON.parse(JSON.stringify(DATA)); if (d.skills) { d.skills.history = [{ts: 1798550000, date: '2026-12-29 15:00', profiles: {'demo-profile': {active: 3, index_bytes: 300}}}]; d.skills.top = []; d.skills.never_used = []; d.skills.disabled = []; } const keep = DATA; DATA = d; TAB = 'skills'; render(); const h = el('main').innerHTML; DATA = keep; return h; })()`, ctx);
ok(onePoint.length>200 && !/undefined|NaN/.test(onePoint), 'skills single history point');
ok(onePoint.includes('erster Messpunkt'), 'skills first measurement hint');
// showTip/hideTip mit Attrappen-Element
ctx.__fake={dataset:{tipKey:'ctx-window'},getBoundingClientRect:()=>({left:50,top:50,width:80,height:16,bottom:66}),classList:{add(){},remove(){}}};
vm.runInContext(`showTip(__fake); window.__tipAfterShow = el('tip').textContent; hideTip();`, ctx);
ok((ctx.window.__tipAfterShow||'').includes('context_length'), 'showTip sets tooltip text');
console.log('glossary keys: '+keys.length+', T() uses: '+new Set(used).size);
console.log(fails? 'render check FAILED '+fails : 'render check: ALL OK');
