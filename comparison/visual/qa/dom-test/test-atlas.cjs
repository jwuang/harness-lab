const fs=require('node:fs');const path=require('node:path');const vm=require('node:vm');const assert=require('node:assert/strict');const {parseHTML}=require('linkedom');
const root=path.resolve(__dirname,'../..');const html=fs.readFileSync(path.join(root,'index.html'),'utf8');const {window,document}=parseHTML(html);const timers=[];const storage=new Map();
window.scrollTo=()=>{};window.open=(u)=>{assert.ok(u.startsWith('blob:'));return {};};
window.HTMLElement.prototype.showModal=function(){this.setAttribute('open','');this.open=true;};window.HTMLElement.prototype.close=function(){this.removeAttribute('open');this.open=false;};
const context=vm.createContext({window,document,location:{hash:''},localStorage:{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v)},URL,Blob,Uint8Array,atob,btoa,console,setTimeout:(f,n)=>{timers.push(f);return timers.length},clearTimeout:()=>{}});
for(const s of document.querySelectorAll('script'))vm.runInContext(s.textContent,context,{timeout:15000});
const checks=[];function check(name,fn){fn();checks.push({name,passed:true});}
function click(sel){const e=document.querySelector(sel);assert.ok(e,'Missing '+sel);e.click();}
check('Nine chapter views render with correct headings',()=>{for(const id of ['overview','architecture','sequence','context','permissions','recovery','compare','mini','evidence']){vm.runInContext(`render('${id}')`,context);assert.ok(document.querySelector('main h1'));assert.equal(document.querySelector('nav a[aria-current=page]').getAttribute('href'),'#'+id);}});
check('Four architecture switches and chapter deep links select the pinned diagram',()=>{
  for(const [product,scope] of Object.entries({codex:'ad1dbba',claude:'非官方还原',pi:'v1.8.0',dsh:'0.2.3-alpha.3'})){
    vm.runInContext("render('architecture')",context);
    click('[data-product='+product+']');
    assert.equal(document.querySelector('iframe').getAttribute('data-asset'),product+'-architecture');
    assert.equal(document.querySelector('[data-product='+product+']').getAttribute('aria-pressed'),'true');
    assert.ok(document.querySelector('main').textContent.includes(scope));
    vm.runInContext("render('sequence/"+product+"')",context);
    assert.equal(document.querySelector('iframe').getAttribute('data-asset'),product+'-sequence');
  }
});
check('All four task sequences show their reconstruction scope',()=>{
  vm.runInContext("render('sequence')",context);
  for(const product of ['codex','claude','pi','dsh']){
    click('[data-product='+product+']');
    assert.match(document.querySelector('main').textContent,/任务时序来自源码重建/);
    assert.equal(document.querySelector('iframe').getAttribute('data-asset'),product+'-sequence');
  }
});
check('Control-role selection updates detail and pressed state',()=>{vm.runInContext("render('overview')",context);click('[data-role="0"]');assert.match(document.querySelector('#role-detail').textContent,/下一步意图/);assert.equal(document.querySelector('[data-role="0"]').getAttribute('aria-pressed'),'true');});
check('All four context layers have distinct facts',()=>{vm.runInContext("render('context')",context);for(let i=0;i<4;i++){click(`[data-layer="${i}"]`);assert.ok(document.querySelector('#context-detail h3').textContent.length>8);}assert.match(document.querySelector('#context-detail').textContent,/MEMORY.md/);});
check('Platform toggle distinguishes native Windows and WSL2',()=>{vm.runInContext("render('permissions')",context);click('[data-platform="0"]');assert.match(document.querySelector('#platform-detail').textContent,/不支持shell sandbox/);click('[data-platform="1"]');assert.match(document.querySelector('#platform-detail').textContent,/bubblewrap/);});
check('Comparison filtering and empty state',()=>{vm.runInContext("render('compare')",context);assert.equal(document.querySelectorAll('#compare-body tr').length,11);vm.runInContext("renderCompare('上下文')",context);assert.ok(document.querySelectorAll('#compare-body tr').length>=1);vm.runInContext("renderCompare('nomatch-zzzz')",context);assert.equal(document.querySelectorAll('#compare-body tr').length,0);assert.equal(document.querySelector('#compare-empty').hidden,false);});
check('Every comparison row contains four products with working evidence buttons',()=>{
  vm.runInContext("render('compare')",context);
  assert.equal(document.querySelectorAll('.compare-table thead th').length,6);
  for(const row of document.querySelectorAll('#compare-body tr')){
    const cells=row.querySelectorAll('td');
    assert.equal(cells.length,5);
    for(const cell of Array.from(cells).slice(0,4)) assert.ok(cell.querySelector('[data-source]'));
  }
  vm.runInContext("renderCompare('steering')",context);
  assert.ok(document.querySelector('#compare-body').textContent.includes('steering'));
});
check('Offline recovery observations agree with the downloadable source',()=>{
  vm.runInContext("render('recovery')",context);
  assert.equal(document.querySelectorAll('.probe-table tbody tr').length,3);
  assert.ok(document.querySelector('.probe-table').textContent.includes('TOOL_OUTCOME_UNKNOWN'));
  click('[data-source=E-recovery-probe]');
  const evidence=JSON.parse(document.querySelector('#dialog-body pre').textContent);
  assert.deepEqual(evidence.cases.map(c=>c.dsh.code),['TOOL_NOT_STARTED','TOOL_OUTCOME_UNKNOWN',null]);
  click('#dialog-close');
});
check('New source drawers point to the pinned revisions and embed each research note',()=>{
  for(const [source,sha] of Object.entries({'P-tree':'867444aa','H-projection':'841f76d3'})){
    vm.runInContext("showSource('"+source+"')",context);
    assert.ok(document.querySelector('.source-link').getAttribute('href').includes(sha));
    click('#dialog-close');
    vm.runInContext("showSource('"+source[0]+"-study')",context);
    assert.ok(document.querySelector('#dialog-body pre').textContent.includes('2026-12-04'));
    click('#dialog-close');
  }
});
check('All seven roadmap stages update acceptance criteria',()=>{vm.runInContext("render('mini')",context);for(let i=0;i<7;i++){click(`[data-phase="${i}"]`);assert.match(document.querySelector('#road-detail').textContent,/验收实验/);}});
check('All six experiments marked not run; dialog gives hypotheses',()=>{vm.runInContext("render('evidence')",context);assert.equal(document.querySelectorAll('[data-experiment]').length,6);for(let i=0;i<6;i++){click(`[data-experiment="${i}"]`);assert.match(document.querySelector('#dialog-body').textContent,/未执行/);assert.match(document.querySelector('#dialog-body').textContent,/待检验假设/);click('#dialog-close');}});
check('Source drawer preserves pinned GitHub URL and restored boundary',()=>{vm.runInContext("showSource('R-loop')",context);assert.match(document.querySelector('.source-link').getAttribute('href'),/a8a678cb6244e6770e1e421767ff0987a1d95549/);assert.match(document.querySelector('#dialog-body').textContent,/非官方还原/);click('#dialog-close');});
check('Embedded raw experiment evidence available offline',()=>{vm.runInContext("showSource('E-run')",context);assert.match(document.querySelector('#dialog-body pre').textContent,/"returncode": 1/);click('#dialog-close');});
check('Theme toggling and mobile navigation',()=>{const before=document.documentElement.dataset.theme;click('#theme-toggle');assert.notEqual(document.documentElement.dataset.theme,before);click('#menu-toggle');assert.equal(document.body.classList.contains('menu-open'),true);vm.runInContext("render('overview')",context);assert.equal(document.body.classList.contains('menu-open'),false);});
check('Local diagrams resolve into Blob URLs and download controls exist',()=>{vm.runInContext("render('recovery')",context);assert.match(document.querySelector('iframe').getAttribute('src'),/^blob:/);assert.ok(document.querySelector('[data-save-diagram=recovery]'));click('[data-open-diagram=recovery]');});
check('No external script/style dependencies in the outer atlas',()=>{assert.equal(document.querySelectorAll('script[src],link[rel=stylesheet]').length,0);assert.ok(html.length>6000000);});
const result={kind:'DOM interaction checks, not a browser rendering test',passed:checks.length,checks};
fs.writeFileSync(path.join(root,'qa','dom-interaction-check.json'),JSON.stringify(result,null,2)+'\n');console.log(JSON.stringify({passed:checks.length,kind:result.kind}));
