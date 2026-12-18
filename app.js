'use strict';
// Public mode runs in memory, with no dependencies or external requests.
function analyze(log) {
  const clean=log.replace(/\x1b\[[0-9;]*[a-zA-Z]/g,'');
  const versions=[...new Set([...clean.matchAll(/\byosys\s+(?:version\s+)?v?(\d+\.\d+[\w.+-]*)/gi)].map(m=>m[1]))];
  const version=versions.length===1?versions[0]:null;
  const lines=[], hits=new Set();
  let reason=null;
  if(!versions.length) reason='請先在原來的環境執行 yosys -V，將版本資訊貼在日誌開頭。';
  else if(versions.length>1) reason='偵測到多個版本。請只保留同一次執行的版本與日誌。';
  else if(!['0.40','0.53'].includes(version)) reason='這個版本尚未收錄。目前支援正式版 0.40 與 0.53。';
  const rows=clean.split(/\r\n?|\n/);
  for(let i=0;i<rows.length;i++){
    const text=rows[i].trim().slice(0,500);
    if(!/(?:^|[\s:])(?:error|warning|fatal)\s*:|^(?:錯誤|警告)[：:]/i.test(text))continue;
    lines.push({n:i+1,text});
    for(const card of CATALOG){
      if(!card.match || !(new RegExp(card.match,'i')).test(text)) continue;
      if(card.id==='option' && !/\bcheck\s+-force-detailed-loop-check(?![\w-])/i.test(clean))continue;
      if(card.id==='file' && !/\.s?v(?:h)?\b|read_verilog/i.test(clean))continue;
      hits.add(card);
    }
    if(lines.length>100)break;
  }
  const card=hits.size===1?[...hits][0]:null;
  if(!hits.size)reason ||= '沒有可確認的錯誤。請補上失敗命令、第一個 ERROR 和附近的 Warning。';
  else if(!card || lines.length>100)reason ||= '有多種診斷線索。請分別貼上每一段失敗記錄。';
  else if(card.id==='option' && version!=='0.40')reason ||= '此版本的 help check 列出該選項。請確認實際執行檔與完整命令。';
  const slug=version==='0.53'?'v0.53':'0.40';
  const answer=reason?null:{...card,version,key:version+'/'+card.id,
    url:'https://yosyshq.readthedocs.io/projects/yosys/en/'+slug+'/cmd/'+card.cmd+'.html'};
  return {version,lines:lines.slice(0,6),answer,reason,stage:card?.cmd};
}

const examples=[
  ['選項版本不符', "Yosys 0.40\n\n-- Running command \u0060check -force-detailed-loop-check' --\n\nERROR: Command syntax error: Unknown option\n> check -force-detailed-loop-check\n>       ^"],
  ['缺少子模組', "Yosys 0.53\n\n2. Executing HIERARCHY pass\nERROR: Module \u0060\\child' referenced in module \u0060\\top' in cell \u0060\\u' is not part of the design."],
  ['訊號未驅動', "Yosys 0.40\n\n4. Executing CHECK pass\nChecking module top...\nWarning: Wire top.\\lost is used but has no driver.\nERROR: Found 1 problems in 'check -assert'."],
  ['組合迴路', "Yosys 0.53\n\n4. Executing CHECK pass\nWarning: found logic loop in module top:\n    cell $and$design.v:1$2 ($and)\n    cell $not$design.v:1$1 ($not)\nERROR: Found 1 problems in 'check -assert'."],
  ['多重驅動', "Yosys 0.40\n4. Executing CHECK pass\nChecking module top...\nWarning: multiple conflicting drivers for top.$or$design.v:1$2_Y:\n    port Y[0] of cell $or$design.v:1$2 ($or)\n    port Y[0] of cell $and$design.v:1$1 ($and)\nERROR: Found 1 problems in 'check -assert'."],
  ['版本衝突', "Yosys 0.40\nYosys 0.53\nWarning: multiple conflicting drivers for bus[0]"]
];

function boot(){
  const $=id=>document.getElementById(id);
  const engine=document.documentElement.dataset.engine;
  const log=$('log'), box=$('result'), run=$('run');
  let seq=0,busy=false;
  function put(parent,name,txt,cls){
    const node=document.createElement(name);
    if(cls)node.className=cls;
    if(txt)node.textContent=txt;
    parent.append(node);
    return node;
  }
  if(engine!=='browser'){
    $('badge').textContent=engine==='ai'?'本機 Qwen · CPU':'本機 FastAPI · 規則比對';
    $('privacy').textContent='只傳至本機 127.0.0.1。服務不保存原始日誌，也不執行輸入的命令。';
  }
  function update(selected=-1){
    seq++;
    const n=log.value.split('\n').length;
    $('count').textContent=n+' 行 · '+log.value.length.toLocaleString()+' / 20,000';
    $('nums').textContent=Array.from({length:n},(_,i)=>i+1).join('\n');
    $('nums').scrollTop=log.scrollTop;
    [...$('presets').querySelectorAll('button')].forEach((b,i)=>b.setAttribute('aria-pressed',String(i===selected)));
    $('tag').textContent='';
    box.replaceChildren();
    put(box,'p',log.value.trim()?'按下「分析日誌」或 Ctrl + Enter 查看結果。':'請貼上日誌，或從上方選一個範例。','hint');
    run.disabled=busy||!log.value.trim();
  }
  function render(data){
    box.replaceChildren();
    const a=data.answer;
    $('tag').textContent=[data.version,data.stage].filter(Boolean).join(' / ');
    put(box,'h3',a?a.title:'需要更多資訊',a?'':'warn');
    if(data.lines.length){
      put(box,'h4','關鍵日誌');
      put(box,'pre',data.lines.map(l=>'L'+l.n+'  '+l.text).join('\n'),'context');
    }
    if(!a){put(box,'p',data.reason,'hint');return}
    if (a.id==='option') put(box,'p','check -force-detailed-loop-check','command');
    put(box,'h4','建議排查順序');
    const list=put(box,'ol');
    for(const item of a.steps)put(list,'li',item);
    const src=put(box,'div','','source');
    const link=put(src,'a','官方文件 · Yosys '+a.version+' / '+a.cmd+' ↗');
    link.href=a.url;link.rel='noopener noreferrer';link.target='_blank';
    put(src,'p',a.evidence);
    put(src,'code',a.anchor);
  }
  async function submit(){
    if(busy||!log.value.trim())return;
    const current=++seq;
    busy=true;run.disabled=true;
    $('presets').querySelectorAll('button').forEach(b=>b.disabled=true);
    box.replaceChildren();
    put(box,'p',engine==='ai'?'正在本機比對版本與文件，等待 Qwen 選擇證據…':'正在分析…','hint');
    try{
      let data;
      if(engine==='browser') data=analyze(log.value);
      else {
        const response=await fetch('/api/diagnose',{method:'POST',headers:{'Content-Type':'application/json'},
          body:JSON.stringify({log:log.value}),credentials:'omit',cache:'no-store',redirect:'error'});
        if(!response.ok)throw Error('local service');
        data=await response.json();
      }
      if(seq===current)render(data);
    }catch{
      if(seq===current)box.textContent='本機分析暫時無法完成。請確認服務已啟動，稍後再試。';
    }finally{
      busy=false;run.disabled=!log.value.trim();
      $('presets').querySelectorAll('button').forEach(b=>b.disabled=false);
    }
  }
  function select(i){
    log.value=examples[i][1];log.scrollTop=0;log.scrollLeft=0;update(i);submit();
  }
  examples.forEach(([label],i)=>{
    const btn=put($('presets'),'button',label);
    btn.addEventListener('click',()=>select(i));
  });
  log.addEventListener('input',()=>update());
  log.addEventListener('scroll',()=>{$('nums').scrollTop=log.scrollTop});
  log.addEventListener('keydown',e=>{if(e.ctrlKey&&e.key==='Enter'){e.preventDefault();submit()}});
  $('clear').addEventListener('click',()=>{log.value='';update();log.focus()});
  run.addEventListener('click',submit);
  select(0);
}
if(typeof document!=='undefined')boot();
