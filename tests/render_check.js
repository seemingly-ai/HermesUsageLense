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
for (const t of ['overview','attention','context','agents','projects','models','history','sessions']) {
  vm.runInContext(`TAB='${t}'; render();`, ctx);
  const h=mk('main').innerHTML;
  ok(h.length>200,'tab '+t+' '+h.length);
  ok(!/undefined|NaN/.test(h), 'tab '+t+' undefined/NaN');
  if(t==='overview' && isDemo) ok(h.includes('€'),'cost shown');
  if(t==='context') ok(h.includes('Zuletzt aktive Session') && h.includes('80.000'),'context');
  if(t==='models' && isDemo) ok((h.match(/class="price"/g)||[]).length===4,'price inputs');
  if(t==='projects' && isDemo) ok(h.includes('Website Relaunch'),'projects');
  if(t==='history') ok(h.includes('chart'),'chart');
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
for (const t of ['overview','attention','context','agents','projects','models','history','sessions']) {
  vm.runInContext(`TAB='${t}'; render();`, ctx);
  const h=mk('main').innerHTML;
  const tips=[...h.matchAll(/data-tip-key="([^"]+)"/g)].map(m=>m[1]);
  ok(tips.length>=3,'tab '+t+' tips '+tips.length);
  for(const k of tips) ok(keys.includes(k),'tab '+t+' unknown tip key '+k);
}
// showTip/hideTip mit Attrappen-Element
ctx.__fake={dataset:{tipKey:'ctx-window'},getBoundingClientRect:()=>({left:50,top:50,width:80,height:16,bottom:66}),classList:{add(){},remove(){}}};
vm.runInContext(`showTip(__fake); window.__tipAfterShow = el('tip').textContent; hideTip();`, ctx);
ok((ctx.window.__tipAfterShow||'').includes('context_length'), 'showTip sets tooltip text');
// ---- Verlauf: Achsen/Ticks/Raster, lineare Standard-Skala, Log-Toggle ----
vm.runInContext("HIST_LOG=false; TAB='history'; render();", ctx);
const hh=mk('main').innerHTML;
ok(/class="y-axis"/.test(hh) && hh.includes('Tokens'),'history y-axis + unit');
ok((hh.match(/class="ytick"/g)||[]).length>=3,'history y-ticks');
ok(/<div class="grid"[^>]*>(?:(?!<\/div>)[\s\S])*<i /.test(hh),'history grid lines');
ok((hh.match(/class="xtick"/g)||[]).length>=3,'history x-ticks');
ok(/class="scale-btn"[^>]*id="histScale"/.test(hh),'history scale toggle');
const colParts=hh.split('<div class="col"').slice(1);
ok(colParts.length>0,'history columns');
let segSumOk=colParts.length>0;
for(const cp of colParts){
  const cm=cp.match(/data-h="([\d.]+)"/);
  if(!cm){segSumOk=false;break;}
  const colH=parseFloat(cm[1]);
  const segHs=[...cp.matchAll(/class="seg"[^>]*data-h="([\d.]+)"/g)].map(m=>parseFloat(m[1]));
  if(!segHs.length){segSumOk=false;break;}
  const sum=segHs.reduce((a,b)=>a+b,0);
  if(Math.abs(sum-colH)>Math.max(0.05,colH*0.01)){segSumOk=false;break;}
}
ok(segSumOk,'history segments sum to day bar (linear)');
vm.runInContext("HIST_LOG=true; TAB='history'; render();", ctx);
const hl=mk('main').innerHTML;
ok(hl!==hh && hl.includes('Skala: Log'),'history log toggle rerender');
ok(!/undefined|NaN/.test(hl),'history log undefined/NaN');
ok((hl.match(/class="ytick"/g)||[]).length>=3,'history log y-ticks');
// Geometrie: Y-Label-Position == Rasterlinien-Position (gleiche Prozentwerte),
// und .y-scale beginnt bündig mit .grid/.chart (Tokens-Label aus dem Flow).
for(const [label,h] of [['linear',hh],['log',hl]]){
  const tickPos=[...h.matchAll(/class="ytick" style="bottom:([\d.]+)%"/g)].map(m=>m[1]).sort();
  const gridPos=[...h.matchAll(/<i style="bottom:([\d.]+)%"><\/i>/g)].map(m=>m[1]).sort();
  ok(tickPos.length>=3 && JSON.stringify(tickPos)===JSON.stringify(gridPos),`history ${label} ytick y == gridline y`);
}
const style=html.match(/<style>([\s\S]*?)<\/style>/)[1];
ok(/\.y-unit\s*\{[^}]*position:\s*absolute/.test(style)&&!/\.y-unit\s*\{[^}]*margin-bottom/.test(style),'history y-unit out of flow (no 22px offset)');
ok(/\.y-axis\s*\{[^}]*\}/.test(style)&&!/\.y-axis\s*\{[^}]*flex-direction:\s*column/.test(style),'history y-axis no column flow before y-scale');
ok(/\.y-scale\s*\{\s*position:\s*relative;\s*height:\s*180px;\s*\}/.test(style)
   &&/\.plot \.grid\s*\{[^}]*top:\s*0;\s*height:\s*180px/.test(style)
   &&/\.chart\s*\{[^}]*height:\s*180px/.test(style),'history y-scale/grid/chart share top=0 and 180px');
vm.runInContext("HIST_LOG=false;", ctx);
console.log('glossary keys: '+keys.length+', T() uses: '+new Set(used).size);
console.log(fails? 'render check FAILED '+fails : 'render check: ALL OK');
