// Renders every tab of a self-contained dashboard file (default: examples/demo.html) in a Node VM.
//   node tests/render_check.js [file.html]

const fs=require('fs'), vm=require('vm');
const html=fs.readFileSync(process.argv[2] || require('path').join(__dirname,'..','examples','demo.html'),'utf8');
const blocks=[...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map(m=>m[1]);
const els={}; const mk=id=>els[id]||(els[id]={id,innerHTML:'',textContent:'',value:'',style:{},dataset:{},addEventListener(){},className:'',classList:{toggle(){},add(){},remove(){}}});
const document={getElementById:mk, querySelectorAll:()=>[], querySelector:()=>null};
const ctx={document, window:{}, console, fetch:()=>new Promise(()=>{}), Intl, Date, Math, JSON, setTimeout, clearTimeout, Promise, navigator:{}};
vm.createContext(ctx); for(const b of blocks) vm.runInContext(b, ctx);
let fails=0; const ok=(c,m)=>{ if(!c){fails++; console.log('FAIL',m);} };
vm.runInContext(`DATA = window.__DATA__;`, ctx);
for (const t of ['overview','context','agents','projects','models','history','sessions']) {
  vm.runInContext(`TAB='${t}'; render();`, ctx);
  const h=mk('main').innerHTML;
  ok(h.length>200,'tab '+t+' '+h.length);
  ok(!/undefined|NaN/.test(h), 'tab '+t+' undefined/NaN');
  if(t==='overview') ok(h.includes('29,')||h.includes('128,')||h.includes('€')||h.includes('€'.normalize()),'cost shown');
  if(t==='context') ok(h.includes('Zuletzt aktive Session') && h.includes('80.000'),'context');
  if(t==='models') ok((h.match(/class="price"/g)||[]).length===4,'price inputs');
  if(t==='projects') ok(h.includes('Website Relaunch'),'projects');
  if(t==='history') ok(h.includes('chart'),'chart');
}
console.log(fails? 'render check FAILED '+fails : 'render check: ALL OK');
