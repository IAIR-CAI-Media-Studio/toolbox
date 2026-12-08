'use strict';
const frame=$('editor'), doc=()=>frame.contentDocument, body=()=>doc().querySelector('main');
let db,range,selected,observer,revision=0,pending,previous,templateDoc,templateTitle,page=0,online=true,theme='light',rendered,reviewing=false,reviewSeq=0;
const policy="default-src 'none'; img-src data: https://statics.xiumi.us https://img.xiumi.us https://mmbiz.qpic.cn; style-src 'unsafe-inline'; font-src 'none'; base-uri 'none'";
function shell(html){return '<!doctype html><meta charset=utf-8><meta http-equiv="Content-Security-Policy" content="'+policy+'"><style>*{box-sizing:border-box}body{margin:0;font:16px/1.65 Arial,sans-serif;overflow-wrap:break-word}main{outline:0;min-height:240px}img{max-width:100%}[data-picked]{outline:3px solid #b96f4e;outline-offset:-3px}</style><main>'+html+'</main>'}
function dbAction(mode,key,value){return new Promise((resolve,reject)=>{let tx=db.transaction('draft',mode),store=tx.objectStore('draft');let r=mode==='readonly'?store.get(key):store.put(value,key);tx.oncomplete=()=>resolve(r.result);tx.onerror=()=>reject(tx.error);tx.onabort=()=>reject(tx.error)})}
function state(){const clone=body().cloneNode(true);clone.querySelectorAll('[data-picked]').forEach(i=>i.removeAttribute('data-picked'));return {title:$('title').value.trim()||'未命名图文',html:'<section data-jiantai-page="1" style="box-sizing:border-box;padding:0 '+$('gutter').value+'px">'+clone.innerHTML+'</section>',doc:activeDoc,parent:baseVersion,width:+$('width').value}}
async function persist(){let n=revision;await dbAction('readwrite','current',state());if(n===revision)$('saved').textContent='已保存到本机'}
function changed(){autoStage();revision++;rendered=null;clearTimeout(pending);$('saved').textContent='保存中…';pending=setTimeout(run(async()=>{await persist();outline()}),380)}
function outline(){const root=$('outline');root.replaceChildren();const candidates=[...body().querySelectorAll('h1,h2,h3,strong')].filter(n=>n.textContent.trim().length>1 && n.textContent.trim().length<24);const headings=candidates.filter(n=>/^H[1-3]$/.test(n.tagName)||parseFloat(frame.contentWindow.getComputedStyle(n).fontSize)>=20);const nodes=(headings.length?headings:candidates).slice(0,24);
 for(const n of nodes){const b=document.createElement('button');b.textContent=n.textContent.trim();b.onclick=()=>{edit();window.scrollTo({top:scrollY+frame.getBoundingClientRect().top+n.getBoundingClientRect().top-90,behavior:'smooth'})};root.append(b)}
 if(previous){const b=document.createElement('button');b.textContent='↶ 恢复上一稿';b.onclick=run(()=>switchDraft(previous));root.append(b)}}
function remember(){let sel=doc().getSelection();if(sel.rangeCount && body().contains(sel.anchorNode))range=sel.getRangeAt(0).cloneRange()}
function restore(){frame.contentWindow.focus();let sel=doc().getSelection();if(!range||!body().contains(range.commonAncestorContainer)){range=doc().createRange();range.selectNodeContents(body());range.collapse(false)}sel.removeAllRanges();sel.addRange(range)}
function pick(img){if(selected)selected.removeAttribute('data-picked');selected=img;if(img)img.setAttribute('data-picked','');$('pickLabel').firstChild.textContent=img?'替换选中图片':'插入图片'}
async function mount(value){observer?.disconnect();selected=null;range=null;$('title').value=value.title;$('width').value=['360','390','430'].includes(String(value.width))?value.width:390;size();
 await new Promise(resolve=>{frame.onload=resolve;const parsed=new DOMParser().parseFromString(value.html,'text/html'),pageRoot=parsed.body.firstElementChild;const wrapped=parsed.body.children.length===1 && pageRoot?.hasAttribute('data-jiantai-page');$('gutter').value=wrapped?parseInt(pageRoot.style.paddingRight)||0:18;frame.srcdoc=shell(wrapped?pageRoot.innerHTML:value.html)});const b=body();b.addEventListener('contextmenu',editorMenu);b.contentEditable='true';b.style.padding='0 '+$('gutter').value+'px';doc().execCommand('defaultParagraphSeparator',false,'p');
 doc().addEventListener('selectionchange',remember);b.addEventListener('click',e=>{e.preventDefault();pick(e.target.closest('img'));remember()});
 b.addEventListener('input',changed);b.addEventListener('paste',e=>{e.preventDefault();doc().execCommand('insertText',false,e.clipboardData.getData('text/plain'))});
 b.addEventListener('drop',e=>e.preventDefault());observer=new ResizeObserver(()=>{if(!reviewing)frame.style.height=Math.ceil(b.getBoundingClientRect().height+4)+'px'});observer.observe(b);pick(null);outline();edit()}
async function switchDraft(val){if(!referencePanel.hidden)closeReference();clearTimeout(pending);clearTimeout(idleSave);await track('切换前存档');previous=state();await dbAction('readwrite','previous',previous);activeDoc=val.doc||'';baseVersion=val.parent||0;await mount(val);revision++;rendered=null;await track(val.doc?'恢复上一稿':'建立文稿');}
function size(){document.documentElement.style.setProperty('--w',$('width').value+'px')}
function command(cmd,val){edit();restore();doc().execCommand(cmd,false,val);remember();changed()}
function edit(){reviewing=false}
async function snapshot(){await track('预览或导出');const v=state(),id=await post('/api/save',v);return {...id,width:v.width}}
async function images(){if(rendered && rendered.rev===revision)return rendered;const rev=revision,s=await snapshot(),r=await post('/api/render/'+s.id+'/'+s.width);const result={...r,...s,rev};if(rev===revision)rendered=result;return result}
function download(url,name){const a=document.createElement('a');a.href=url;a.download=name;a.click()}
async function copy(){const v=state();const html=new Blob([v.html],{type:'text/html'}),text=new Blob([body().innerText],{type:'text/plain'});await navigator.clipboard.write([new ClipboardItem({'text/html':html,'text/plain':text})]);await track('复制导出');toast('正文已复制，可粘贴到公众号编辑器')}
async function output(kind){if(kind==='copy')await copy();else if(kind==='bundle'){const s=await snapshot();download('/api/article-package/'+s.id,state().title+'-图文.zip');toast('已开始下载图文素材包')}else{toast('正在准备导出…');const v=state(),s=kind==='html'?await snapshot():await images();download(s[kind],v.title+({html:'.html',light:'-浅色.png',dark:'-深色.png',zip:'-分段.zip'})[kind]);toast('已开始下载')}$('exports').close()}
function tab(template){$('templates').hidden=!template;$('format').hidden=template;$('formatTab').setAttribute('aria-pressed',!template);$('templateTab').setAttribute('aria-pressed',template)}
let listVersion=0;
async function list(useOnline){online=useOnline;const turn=++listVersion;$('searchbar').hidden=!online;$('paging').hidden=true;const root=$('results');root.textContent='加载中…';let data;try{data=online?await request('/api/catalog?q='+encodeURIComponent($('query').value)+'&page='+page+'&order='+$('order').value):await request('/api/library')}catch(e){if(turn===listVersion)root.textContent=e.message;return}if(turn!==listVersion)return;root.replaceChildren();
 for(const item of (online?data.results:data)){const b=document.createElement('button');if(online&&item.cover?.startsWith('https://')){const img=new Image();img.loading='lazy';img.alt='';img.src=item.cover;b.append(img)}b.append(document.createTextNode((item.goods_id?'#'+item.goods_id+' · ':'')+(item.title||item.name)+(item.author?' · '+item.author:'')));b.onclick=run(async()=>{b.disabled=true;try{let id=item.template;if(!id){toast('正在从秀米获取模板…');id=(await post('/api/acquire/'+item.goods_id)).template}await choose(id,item.title||item.name,item.goods_id)}finally{b.disabled=false}});root.append(b);if(online && item.preview?.startsWith('https://')){const a=document.createElement('a');a.href=item.preview;a.target='_blank';a.rel='noopener noreferrer';a.textContent='秀米原版预览 · #'+item.goods_id;root.append(a)}}
 if(!root.childNodes.length)root.textContent='没有找到匹配的模板。';if(online){$('paging').hidden=false;$('prev').disabled=page===0;$('next').disabled=data.next_page==null}}
async function choose(id,name,goods){templateGoods=goods||null;templateId=id;const data=await request('/api/templates/'+id);templateDoc=new DOMParser().parseFromString(data.html,'text/html').body.firstElementChild;templateTitle=name;$('templateName').textContent=(goods?'#'+goods+' · ':'')+name;$('block').replaceChildren();for(const b of data.blocks)$('block').add(new Option((b.index+1)+' · '+(b.text?.slice(0,26)||'图形组件'),b.index));sample();$('choose').showModal();$('useTemplate').focus()}
function block(){return templateDoc.children[+$('block').value]}
function slots(node){const walk=node.ownerDocument.createTreeWalker(node,NodeFilter.SHOW_TEXT);const result=[];while(walk.nextNode())if(walk.currentNode.textContent.replace(/\u200b/g,'').trim())result.push(walk.currentNode);return result}
function sample(){const wrap=templateDoc.cloneNode(false);wrap.append(block().cloneNode(true));$('sample').srcdoc=shell(wrap.outerHTML);$('slot').replaceChildren();slots(block()).forEach((n,i)=>$('slot').add(new Option(n.textContent.trim().slice(0,24),i)));$('applyText').disabled=!range?.toString().trim()||!$('slot').options.length}
$('applyText').onclick=()=>{const wrap=templateDoc.cloneNode(false),clone=block().cloneNode(true);slots(clone)[+$('slot').value].textContent=range.toString();wrap.append(clone);$('choose').close();command('insertHTML',wrap.outerHTML)};
async function init(){db=await new Promise((ok,no)=>{let r=indexedDB.open('jiantai-studio',1);r.onupgradeneeded=()=>r.result.createObjectStore('draft');r.onsuccess=()=>ok(r.result);r.onerror=()=>no(r.error)});previous=await dbAction('readonly','previous');const cached=await dbAction('readonly','current'),q=new URLSearchParams(location.search),id=q.get('doc'),n=Number(q.get('v')||0);
 let v=cached||await request('/api/start');
 if(q.has('new'))v={title:'未命名图文',html:'<section><p>在这里开始写作。</p></section>'};
 else if(id && !(cached?.doc===id && n && cached.parent===n)){v=await request('/api/version/'+encodeURIComponent(id)+'/'+n);v.parent=v.n}
 activeDoc=v.doc||'';baseVersion=v.parent||0;await mount(v);bindHistory();await track('建立文稿');badge();const pinned=sessionStorage.getItem('reference:'+activeDoc);if(pinned)await openReference(JSON.parse(pinned))}
$('width').onchange=()=>{size();changed()};$('title').oninput=changed;
document.querySelectorAll('[data-cmd]').forEach(b=>{b.onmousedown=e=>e.preventDefault();b.onclick=()=>command(b.dataset.cmd)});
$('fontsize').onchange=e=>{const size=e.target.value;if(!size)return;command('fontSize','7');for(const el of body().querySelectorAll('font[size="7"]')){el.removeAttribute('size');el.style.fontSize=size+'px'}changed();e.target.value=''};
$('color').onchange=e=>command('foreColor',e.target.value);
$('line').onchange=e=>{if(!e.target.value)return;edit();restore();const start=range.startContainer;const el=(start.nodeType===1?start:start.parentElement).closest('p,li,h1,h2,h3,div,section')||body();el.style.lineHeight=e.target.value;changed();e.target.value=''};
$('picture').onchange=run(async e=>{const f=e.target.files[0];if(!f)return;e.target.value='';if(f.size>12000000||!['image/png','image/jpeg','image/webp','image/gif'].includes(f.type))throw Error('请选择 12 MB 以内的 PNG、JPEG、WebP 或 GIF');const url=await new Promise((ok,no)=>{const rd=new FileReader();rd.onload=()=>ok(rd.result);rd.onerror=no;rd.readAsDataURL(f)});const im=new Image();im.src=url;await im.decode();edit();if(selected){selected.src=url;selected.removeAttribute('srcset');selected.removeAttribute('height');selected.style.height='auto';selected.setAttribute('data-ratio',im.height/im.width);selected.setAttribute('data-w',im.width)}else command('insertHTML','<img style="max-width:100%;height:auto" src="'+url+'">');changed()});
$('export').onclick=()=>$('exports').showModal();document.querySelectorAll('[data-action]').forEach(b=>b.onclick=run(async()=>{b.disabled=true;try{await output(b.dataset.action)}finally{b.disabled=false}}));
document.querySelectorAll('.close').forEach(b=>b.onclick=()=>b.closest('dialog').close());
$('formatTab').onclick=()=>tab(false);$('templateTab').onclick=()=>{tab(true);list(online)};$('local').onclick=()=>list(false);$('online').onclick=()=>{page=0;list(true)};$('search').onclick=$('online').onclick;$('query').onkeydown=e=>{if(e.key==='Enter')$('search').click()};$('prev').onclick=()=>{page--;list(true)};$('next').onclick=()=>{page++;list(true)};$('login').onclick=run(async()=>toast((await post('/api/connect')).next));
$('block').onchange=sample;$('insertBlock').onclick=()=>{const wrap=templateDoc.cloneNode(false);wrap.append(block().cloneNode(true));$('choose').close();command('insertHTML',wrap.outerHTML)};$('useTemplate').onclick=run(async()=>{await switchDraft({title:templateTitle,html:templateDoc.outerHTML});$('choose').close()});
$('newDoc').onclick=()=>$('fresh').showModal();$('confirmNew').onclick=run(async()=>{await switchDraft({title:'未命名图文',html:'<section><p>在这里开始写作。</p></section>'});$('fresh').close()});
$('import').onchange=run(async e=>{const f=e.target.files[0];if(!f)return;e.target.value='';if(f.size>24000000)throw Error('文件超过 24 MB');
 if(/\.docx$/i.test(f.name)){
  toast('正在导入 Word 图文…');
  const res=await request('/api/import-word',{method:'POST',body:f});
  await switchDraft({title:f.name.replace(/\.docx$/i,'').slice(0,300)||'Word 图文',html:res.html});
  toast(res.warnings.length?'已导入，部分 Word 格式可能已简化，请核对图文':'Word 图文已导入');return
 }
 const d=new DOMParser().parseFromString(await f.text(),'text/html');d.querySelectorAll('script,style,iframe,object,embed,form,meta,base,link,button').forEach(n=>n.remove());d.querySelectorAll('*').forEach(n=>[...n.attributes].forEach(a=>{if(a.name.startsWith('on'))n.removeAttribute(a.name)}));await switchDraft({title:d.title||f.name,html:(d.querySelector('#article')||d.body).innerHTML})});
run(init)();

let versionListKey='';
async function refreshVersions(){const k=activeDoc+'/'+baseVersion;if(!activeDoc||k===versionListKey)return;
 const h=await request('/api/history/'+activeDoc);if(k!==activeDoc+'/'+baseVersion)return;versionListKey=k;
 const select=$('editorVersion');select.replaceChildren(...h.versions.map(v=>new Option('v'+v.n+' · '+v.stage,v.n)));select.value=baseVersion;
 select.onchange=run(async()=>{const n=Number(select.value);await track('切换版本前存档');location.assign(route('editor',activeDoc,n))})
}
function editorMenu(e){
 e.preventDefault();const root=body(),sel=doc().getSelection(),img=e.target.closest('img');
 const selection=sel.rangeCount&&!sel.isCollapsed?sel.getRangeAt(0):null;
 const onSelection=selection&&root.contains(selection.commonAncestorContainer)&&
  ([...selection.getClientRects()].some(r=>e.clientX>=r.left&&e.clientX<=r.right&&e.clientY>=r.top&&e.clientY<=r.bottom)||e.button!==2);
 const chosen=onSelection?selection.cloneRange():null;
 const paragraph=e.target.closest('p,h1,h2,h3,li')||e.target;
 const target=img||paragraph;
 function path(node){const a=[];while(node&&node!==root){a.unshift(Array.prototype.indexOf.call(node.parentNode.childNodes,node));node=node.parentNode}return a.join('/')}
 const quote=chosen?.toString()||target.textContent.trim();
 const anchor=img?'图片 #'+([...root.querySelectorAll('img')].indexOf(img)+1)+' · '+path(img):chosen?'正文节点 '+path(chosen.startContainer)+':'+chosen.startOffset+' → '+path(chosen.endContainer)+':'+chosen.endOffset:'段落节点 '+path(target);
 const makeTask=async copy=>{
  const note=prompt('希望如何修改这一处？')?.trim();if(!note)return;
  if(note.length>3500)throw Error('修改要求请控制在 3500 字以内');
  const v=await track('局部修改起点'),original=img?(img.alt||'正文图片'):quote;
  const excerpt=original.length>1800?original.slice(0,900)+'〔中间省略〕'+original.slice(-900):original;
  const text=['请仅修改以下位置，保留文稿其他部分。',v.doc+' @v'+v.n,'位置以编辑器正文为根，路径按 childNodes 从 0 编号。',anchor,'原文或图片说明：'+excerpt,'修改要求：'+note].join('\n');
  const j=await post('/api/edit-request',{doc:v.doc,base:v.n,note:text});
  if(copy){const handoff=text+'\n通过同一工作室的 xiumi-wechat MCP 调用 read_edit_request 读取 '+j.id+'，完成后用 finish_edit_request 提交新版本。';
   try{await navigator.clipboard.writeText(handoff);toast('已复制局部修改任务 '+j.id)}catch{agentReceipt({...j,note:text})}
  }else agentReceipt({...j,note:text})
 };
 const pos=frame.getBoundingClientRect(),items=[['全选正文文字',()=>{const r=doc().createRange();r.selectNodeContents(root);frame.contentWindow.focus();sel.removeAllRanges();sel.addRange(r);remember()}]];
 if(img)items.unshift(['替换这张图片',()=>{pick(img);$('picture').click()}]);else if(quote)items.push(['复制文字',()=>navigator.clipboard.writeText(quote)]);
 if(img||quote)items.push(['请求 AI 修改此处',()=>makeTask(false)],['复制局部任务给其他 AI',()=>makeTask(true)]);
 contextActions(pos.left+e.clientX,pos.top+e.clientY,items)
}

const referencePanel=$('referencePanel'),referenceKind=$('referenceKind'),referenceItem=$('referenceItem'),referenceVersion=$('referenceVersion');
let referenceTurn=0;
function showReference(open){
 referencePanel.hidden=!open;$('comparison').classList.toggle('withReference',open);
 $('toggleReference').setAttribute('aria-expanded',String(open));
}
function closeReference(){
 referenceTurn++;showReference(false);$('referenceFrame').removeAttribute('srcdoc');sessionStorage.removeItem('reference:'+activeDoc)
}
async function loadReference(level='source',preferred={}){
 const turn=++referenceTurn,kind=referenceKind.value,isArticle=kind==='article',status=$('referenceStatus'),preview=$('referenceFrame');
 const live=()=>turn===referenceTurn&&!referencePanel.hidden;
 status.textContent='正在载入参考…';preview.removeAttribute('srcdoc');referenceVersion.hidden=!isArticle;
 try{
  if(level==='source'){
   referenceItem.replaceChildren();referenceVersion.replaceChildren();
   const list=await request(isArticle?'/api/manuscripts':'/api/library');if(!live())return;
   for(const item of list){
    const label=isArticle?item.title+' · '+item.doc:(item.goods_id?'#'+item.goods_id+' · ':'')+(item.title||item.name||item.template);
    referenceItem.add(new Option(label,isArticle?item.doc:item.template))
   }
   const wanted=preferred.item||(isArticle?activeDoc:'');
   if([...referenceItem.options].some(o=>o.value===wanted))referenceItem.value=wanted;
  }
  const item=referenceItem.value;
  if(!item){status.textContent=isArticle?'暂无可参考的文稿':'暂无已获取模板，可从秀米模板库选择模板并在参考栏打开。';return}
  if(isArticle&&level!=='version'){
   referenceVersion.replaceChildren();
   const h=await request('/api/history/'+encodeURIComponent(item));if(!live())return;
   for(const v of h.versions)referenceVersion.add(new Option('v'+v.n+' · '+v.stage,v.n));
   const target=h.versions.find(v=>v.n===Number(preferred.version))||
    (item===activeDoc&&h.versions.find(v=>v.n<baseVersion))||h.versions[0];
   if(!target){status.textContent='此文稿暂无可参考的版本';return}
   referenceVersion.value=target.n;
  }
  const version=isArticle?referenceVersion.value:'';
  const result=await request(isArticle?'/api/version/'+encodeURIComponent(item)+'/'+version:'/api/templates/'+encodeURIComponent(item));
  if(!live())return;
  let markup=result.html;
  if(isArticle){const title=document.createElement('h1');title.textContent=result.title;title.style.cssText='margin:0;padding:14px 12px;border-bottom:1px solid #eee5db;font:600 16px/1.5 system-ui';markup=title.outerHTML+markup}
  preview.srcdoc=shell(markup);status.textContent='';sessionStorage.setItem('reference:'+activeDoc,JSON.stringify({kind,item,version}));
 }catch(err){if(live())status.textContent=err.message}
}
function openReference(preferred={}){
 showReference(true);referenceKind.value=preferred.kind||'article';return loadReference('source',preferred)
}
$('toggleReference').onclick=()=>referencePanel.hidden?openReference():closeReference();
$('closeReference').onclick=closeReference;
referenceKind.onchange=()=>loadReference();referenceItem.onchange=()=>loadReference('item');referenceVersion.onchange=()=>loadReference('version');
$('pinTemplate').onclick=()=>{$('choose').close();openReference({kind:'template',item:templateId})};
