'use strict';
const query=new URLSearchParams(location.search);
let docs=[],current,historyData;
const archived=query.get('archived')==='1';
if(archived){$('archiveView').href='/manuscripts';$('archiveView').textContent='返回文稿列表'}
function openMenu(e,items){
 e.preventDefault();e.stopPropagation();
 const box=e.currentTarget.getBoundingClientRect(),keyboard=!e.clientX&&!e.clientY;
 contextActions(keyboard?box.left:e.clientX,keyboard?box.bottom:e.clientY,items)
}
function moreButton(label,open){
 const b=document.createElement('button');b.type='button';b.textContent='⋯';b.title=label;b.setAttribute('aria-label',label);b.setAttribute('aria-haspopup','menu');b.onclick=open;return b
}
async function copyValue(value){await navigator.clipboard.writeText(value);toast('已复制')}
function askFor(v){
 $('agentBase').textContent=v.doc+' @v'+v.n;$('agentNote').value='';$('submitJob').hidden=false;$('handoff').replaceChildren();
 $('submitJob').onclick=run(async()=>{const note=$('agentNote').value.trim();if(!note)throw Error('请填写修改要求');const j=await post('/api/edit-request',{doc:v.doc,base:v.n,note});agentReceipt({...j,note})});
 $('agentDialog').showModal()
}
function docMenu(e,d){
 const edit=route('editor',d.doc,d.n);
 const items=archived?[]:[
  ['编辑主版本 v'+d.n,()=>location.assign(edit)],['预览主版本',()=>location.assign(route('preview',d.doc,d.n))],
  ['查看阶段版本',()=>location.assign(route('manuscripts',d.doc,d.n))],['请求 Agent 修改主版本',()=>askFor(d)]];
 items.push(['复制文稿编号',()=>copyValue(d.doc)],['复制文稿链接',()=>copyValue(new URL(route('manuscripts',d.doc,0,archived?{archived:1}:{}),location.origin).href)]);
 items.push([archived?'还原整篇文稿':'整篇移入回收站',async()=>{
  if(!archived&&!confirm('将《'+d.title+'》及其阶段版本移入文稿回收站？可随时还原。'))return;
  await post('/api/manuscripts/'+d.doc+'/'+(archived?'recover':'archive'));location.assign(archived?route('manuscripts',d.doc):'/manuscripts')
 }]);openMenu(e,items)
}
function link(text,href){const a=document.createElement('a');a.className='pageLink';a.textContent=text;a.href=href;return a}
function list(){const q=$('findDoc').value.trim().toLowerCase();const rows=docs.filter(d=>(d.title+d.doc).toLowerCase().includes(q));
 $('docList').replaceChildren();for(const d of rows){const a=link(d.title,route('manuscripts',d.doc,d.n,archived?{archived:1}:{}));a.className='manuscriptRow';const id=document.createElement('small');id.textContent=d.doc+' · v'+d.n;a.append(id);if(current?.doc===d.doc)a.setAttribute('aria-current','page');const row=document.createElement('div');row.className='docActionsRow';const open=e=>docMenu(e,d);row.oncontextmenu=open;row.append(a,moreButton('文稿操作 · '+d.title,open));$('docList').append(row)}
 if(!rows.length)$('docList').textContent=q?'没有找到匹配的文稿。':archived?'文稿回收站为空。':'暂无文稿。可继续编辑本机草稿，或新建文稿。'}
async function start(){docs=await request('/api/manuscripts'+(archived?'?archived=true':''));current=query.has('doc')?docs.find(d=>d.doc===query.get('doc')):docs[0];list();if(!current){if(query.has('doc'))toast('找不到指定文稿');return}
 if(archived)return;
 historyData=await request('/api/history/'+current.doc);const v=historyData.versions.find(v=>v.n===Number(query.get('v')))||current;
 $('details').hidden=false;$('historyTitle').textContent=v.title;$('docRef').textContent=v.doc+' · v'+v.n;$('openEditor').href=route('editor',v.doc,v.n);$('openReview').href=route('preview',v.doc,v.n);
 for(const ver of historyData.versions){const row=document.createElement('div');row.className='versionrow';const label=document.createElement('span');label.textContent='v'+ver.n+'　'+ver.stage+(ver.n===historyData.head?' · 主版本':'')+(ver.parent?'　← v'+ver.parent:'');
 row.append(label,link('预览',route('preview',v.doc,ver.n)),link('对照',route('preview',v.doc,v.n,{against:ver.n===v.n?ver.parent:ver.n})),actionButton('恢复',async()=>{const r=await post('/api/restore/'+v.doc+'/'+ver.n+'/'+historyData.head);location.assign(route('manuscripts',v.doc,r.n))}));const menu=e=>versionMenu(e,ver,historyData.head);row.oncontextmenu=menu;const more=moreButton('版本操作 · v'+ver.n,menu);row.append(more);$('timeline').append(row)}
 for(const item of historyData.trash||[])$('timeline').append(actionButton('从回收站还原 v'+item.n+' · '+item.stage,async()=>{await post('/api/version-action/'+v.doc+'/'+item.n+'/recover');location.reload()}));
 for(const j of historyData.requests)$('jobList').append(actionButton(j.id+' · '+(j.result?'已提交 v'+j.result:j.state||'待处理'),()=>agentReceipt(j)));
 const target=historyData.requests.find(j=>j.id===query.get('request'));if(target)agentReceipt(target);
 $('askBtn').onclick=()=>askFor(v);
 $('historyTitle').oncontextmenu=e=>docMenu(e,current);

}
$('findDoc').oninput=list;document.querySelectorAll('.close').forEach(b=>b.onclick=()=>b.closest('dialog').close());run(start)();

run(async()=>{const entries=await request('/api/terminals');for(const [name,url] of Object.entries(entries)){if(!url)continue;if(url==='desktop')$('terminalLinks').append(actionButton(name,async()=>{await post('/api/terminal/'+name);toast('已打开终端')}));else{const a=link(name,url);a.target='_blank';a.rel='noopener noreferrer';$('terminalLinks').append(a)}}if(!$('terminalLinks').children.length)$('terminalLinks').textContent='可在修改请求中调用工作室配置的 Agent。'})();

function versionMenu(e,ver,head){
 e.preventDefault();const url=route('editor',ver.doc,ver.n);
 const other=ver.n===head?historyData.versions.find(v=>v.n!==head)?.n:ver.n;
 openMenu(e,[['编辑 v'+ver.n,()=>location.assign(url)],['预览此版本',()=>location.assign(route('preview',ver.doc,ver.n))],...(other?[[ver.n===head?'与 v'+other+' 对照':'与主版本对照',()=>location.assign(route('preview',ver.doc,head,{against:other}))]]:[]),['请求 Agent 修改此版本',()=>askFor(ver)],['复制版本链接',()=>navigator.clipboard.writeText(new URL(url,location.origin).href)],['移入回收站',async()=>{if(!confirm('将 v'+ver.n+' 移入回收站？'+(head===ver.n?' 主版本会切换到最近的保留版本。':'')))return;await post('/api/version-action/'+ver.doc+'/'+ver.n+'/delete');location.assign(route('manuscripts',ver.doc))}]])
}

document.querySelector('.libraryPage').oncontextmenu=e=>{if(e.target.closest('button,a,input,textarea,select,#timeline,#jobList')||window.getSelection()?.toString())return;openMenu(e,[['新建文稿',()=>location.assign('/editor?new=1')],['搜索文稿',()=>$('findDoc').focus()],['刷新列表',()=>location.reload()]])};
