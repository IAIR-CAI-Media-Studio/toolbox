'use strict';
const query=new URLSearchParams(location.search);
let docs=[],current,historyData;
function link(text,href){const a=document.createElement('a');a.className='pageLink';a.textContent=text;a.href=href;return a}
function list(){const q=$('findDoc').value.trim().toLowerCase();const rows=docs.filter(d=>(d.title+d.doc).toLowerCase().includes(q));
 $('docList').replaceChildren();for(const d of rows){const a=link(d.title,route('manuscripts',d.doc,d.n));a.className='manuscriptRow';const id=document.createElement('small');id.textContent=d.doc+' · v'+d.n;a.append(id);if(current?.doc===d.doc)a.setAttribute('aria-current','page');$('docList').append(a)}
 if(!rows.length)$('docList').textContent=q?'没有找到匹配的文稿。':'暂无已归档文稿。可继续编辑本机草稿，或新建文稿。'}
async function start(){docs=await request('/api/manuscripts');current=query.has('doc')?docs.find(d=>d.doc===query.get('doc')):docs[0];list();if(!current){if(query.has('doc'))toast('找不到指定文稿');return}
 historyData=await request('/api/history/'+current.doc);const v=historyData.versions.find(v=>v.n===Number(query.get('v')))||current;
 $('details').hidden=false;$('historyTitle').textContent=v.title;$('docRef').textContent=v.doc+' · v'+v.n;$('openEditor').href=route('editor',v.doc,v.n);$('openReview').href=route('preview',v.doc,v.n);
 for(const ver of historyData.versions){const row=document.createElement('div');row.className='versionrow';const label=document.createElement('span');label.textContent='v'+ver.n+'　'+ver.stage+(ver.n===historyData.head?' · 主版本':'')+(ver.parent?'　← v'+ver.parent:'');
 row.append(label,link('预览',route('preview',v.doc,ver.n)),link('对照',route('preview',v.doc,v.n,{against:ver.n===v.n?ver.parent:ver.n})),actionButton('恢复',async()=>{const r=await post('/api/restore/'+v.doc+'/'+ver.n+'/'+historyData.head);location.assign(route('manuscripts',v.doc,r.n))}));const menu=e=>versionMenu(e,ver,historyData.head);row.oncontextmenu=menu;const more=document.createElement('button');more.textContent='⋯';more.title='版本操作';more.onclick=menu;row.append(more);$('timeline').append(row)}
 for(const item of historyData.trash||[])$('timeline').append(actionButton('从回收站还原 v'+item.n+' · '+item.stage,async()=>{await post('/api/version-action/'+v.doc+'/'+item.n+'/recover');location.reload()}));
 for(const j of historyData.requests)$('jobList').append(actionButton(j.id+' · '+(j.result?'已提交 v'+j.result:j.state||'待处理'),()=>agentReceipt(j)));
 const target=historyData.requests.find(j=>j.id===query.get('request'));if(target)agentReceipt(target);
 $('askBtn').onclick=()=>{$('agentBase').textContent=v.doc+' @v'+v.n;$('agentNote').value='';$('submitJob').hidden=false;$('handoff').replaceChildren();$('agentDialog').showModal()};
 $('submitJob').onclick=run(async()=>{const note=$('agentNote').value.trim();if(!note)throw Error('请填写修改要求');const j=await post('/api/edit-request',{doc:v.doc,base:v.n,note});agentReceipt({...j,note})})
}
$('findDoc').oninput=list;document.querySelectorAll('.close').forEach(b=>b.onclick=()=>b.closest('dialog').close());run(start)();

run(async()=>{const entries=await request('/api/terminals');for(const [name,url] of Object.entries(entries)){if(!url)continue;if(url==='desktop')$('terminalLinks').append(actionButton(name,async()=>{await post('/api/terminal/'+name);toast('已打开终端')}));else{const a=link(name,url);a.target='_blank';a.rel='noopener noreferrer';$('terminalLinks').append(a)}}if(!$('terminalLinks').children.length)$('terminalLinks').textContent='可在修改请求中调用工作室配置的 Agent。'})();

function versionMenu(e,ver,head){
 e.preventDefault();const url=route('editor',ver.doc,ver.n);
 const other=ver.n===head?historyData.versions.find(v=>v.n!==head)?.n:ver.n;
 contextActions(e.clientX,e.clientY,[['编辑 v'+ver.n,()=>location.assign(url)],['预览此版本',()=>location.assign(route('preview',ver.doc,ver.n))],...(other?[[ver.n===head?'与 v'+other+' 对照':'与主版本对照',()=>location.assign(route('preview',ver.doc,head,{against:other}))]]:[]),['复制版本链接',()=>navigator.clipboard.writeText(new URL(url,location.origin).href)],['移入回收站',async()=>{if(!confirm('将 v'+ver.n+' 移入回收站？'+(head===ver.n?' 主版本会切换到最近的保留版本。':'')))return;await post('/api/version-action/'+ver.doc+'/'+ver.n+'/delete');location.assign(route('manuscripts',ver.doc))}]])
}
