'use strict';
const $=id=>document.getElementById(id);
function route(page,doc,n,extra={}){const u=new URL('/'+page,location.origin);if(doc)u.searchParams.set('doc',doc);if(n)u.searchParams.set('v',n);for(const [k,v] of Object.entries(extra))if(v)u.searchParams.set(k,v);return u.pathname+u.search}
function toast(text){$('notice').textContent=text;clearTimeout(toast.timer);toast.timer=setTimeout(()=>$('notice').textContent='',4500)}
async function request(path,options){let r=await fetch(path,options);if(!r.ok){let msg=await r.json().catch(()=>({}));throw Error(typeof msg.detail==='string'?msg.detail:'操作未完成，请重试')}return r.json()}
const post=(url,data)=>request(url,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data||{})});
function run(fn){return async e=>{try{await fn(e)}catch(err){toast(err.message)}}}
function actionButton(text,action){const b=document.createElement('button');b.textContent=text;b.onclick=run(action);return b}
function agentReceipt(j){if(!$('agentDialog').open)$('agentDialog').showModal();$('agentDialog').querySelector('.close').textContent='收起到左侧';$('agentBase').textContent=j.doc+' @v'+j.base+(j.goods_id?' · 秀米 #'+j.goods_id:'');$('agentNote').value=j.note||'';$('submitJob').hidden=true;
 const msg='请通过 xiumi-wechat MCP 的 read_edit_request 读取 '+j.id+'，完成修改后调用 finish_edit_request 提交新版本。';
 const box=$('handoff');box.replaceChildren();
 const bar=document.createElement('div');bar.className='agent-actions';box.append(bar);
 const status=document.createElement('p'),panel=document.createElement('section'),log=document.createElement('pre'),trace=document.createElement('details');
 const heading=document.createElement('summary');heading.textContent='执行记录';trace.append(heading,log);trace.open=true;log.className='runlog';status.className='agent-status';panel.className='approval-card';
 bar.append(actionButton('复制请求',async()=>{await navigator.clipboard.writeText(msg);toast('已复制请求')}));
 const launch=[];if(!j.result)for(const agent of ['Codex','Claude','DSH']){const b=actionButton(agent,async()=>{await post('/api/dispatch/'+j.id+'?agent='+agent.toLowerCase());await refresh()});bar.append(b);launch.push(b)}
 box.append(status,panel,trace);
 async function review(a){
 if(panel.dataset.token===(a?.token||''))return;panel.dataset.token=a?.token||'';panel.replaceChildren();if(!a)return;
 const d=a.details,m=d._meta||{},tool=m.tool_name,legacy=a.session_available===undefined;
 const reusable=a.session_available===true||(legacy&&a.method==='mcpServer/elicitation/request'&&m.codex_approval_kind==='mcp_tool_call'&&tool&&d.threadId&&d.serverName&&m.persist?.includes('session')&&!Object.keys(a.fields).length);
 const key=JSON.stringify(['studio-approval',j.id,d.threadId,d.serverName,tool]);
 const inputs={};
 async function answer(allow,session=false){await post('/api/approval/'+j.id,{token:a.token,allow,session,values:Object.fromEntries(Object.entries(inputs).map(([k,s])=>[k,s.value]))});if(legacy&&session)sessionStorage.setItem(key,'yes');await refresh()}
 if(legacy&&reusable&&sessionStorage.getItem(key)==='yes'){try{await answer(true)}catch(e){panel.dataset.token='';throw e}return}
 const label=document.createElement('h3');label.textContent='需要你的许可';const op=document.createElement('code');op.textContent=tool?d.serverName+' / '+tool:a.method;
 const params=document.createElement('pre');params.textContent=JSON.stringify(tool?m.tool_params:d,null,2);panel.append(label,op,params);
 for(const [key,opts] of Object.entries(a.fields)){const select=document.createElement('select');select.setAttribute('aria-label',key);for(const value of opts)select.add(new Option(value,value));inputs[key]=select;panel.append(select)}
 const buttons=document.createElement('div');buttons.className='approval-actions';const once=actionButton('仅允许一次',()=>answer(true));once.className='primary';buttons.append(once);
 if(reusable)buttons.append(actionButton('本次会话始终允许此工具',()=>answer(true,true)));
 buttons.append(actionButton('拒绝',()=>answer(false)));panel.append(buttons);
 if(reusable){const tip=document.createElement('small');tip.textContent='授权仅限本次运行的 '+tool+'。其他工具仍会单独询问。';panel.append(tip)}
 }
 async function refresh(){if(!status.isConnected||!$('agentDialog').open)return;const r=await request('/api/run/'+j.id);if(!status.isConnected)return;status.textContent=r.state+(r.result?' · 已提交 v'+r.result:'');status.dataset.wait=String(Boolean(r.approval));for(const b of launch)b.disabled=!!r.result||['等待审批','运行中'].includes(r.state);const bottom=log.scrollHeight-log.clientHeight-log.scrollTop<12;if(log.textContent!==r.output){log.textContent=r.output;if(bottom)log.scrollTop=log.scrollHeight}trace.hidden=!r.output;await review(r.approval)}
 async function poll(){if(!status.isConnected||!$('agentDialog').open)return;try{await refresh()}catch(e){status.textContent=e.message}setTimeout(poll,1500)}poll()}

function sessionShelf(){
 const shelf=document.createElement('aside');shelf.className='session-shelf';const toggle=document.createElement('button'),list=document.createElement('div'),alert=document.createElement('button');alert.className='session-alert';alert.hidden=true;alert.setAttribute('role','alert');document.body.append(shelf,alert);shelf.append(toggle,list);
 let expanded=sessionStorage.getItem('shelf-open')==='1',last='',jobs=[];
 async function open(j){if(document.querySelector('#editor')&&typeof track==='function')await track('打开工作会话');if($('agentDialog'))agentReceipt(j);else location.assign(route('manuscripts',j.doc,j.base,{request:j.id}))}
 function paint(){toggle.textContent=(expanded?'‹ ':'› ')+'工作会话 · '+jobs.length;toggle.setAttribute('aria-expanded',expanded);list.hidden=!expanded;list.replaceChildren();for(const j of jobs){const btn=actionButton((j.token?'待审批':'运行中')+' · '+j.doc+' / v'+j.base,()=>open(j));btn.title=j.note;list.append(btn)}
 if(!jobs.length)list.append('暂无运行中的会话');
 if('Notification' in window && Notification.permission==='default')list.append(actionButton('启用桌面通知',async()=>{await Notification.requestPermission();paint()}))}
 toggle.onclick=()=>{expanded=!expanded;sessionStorage.setItem('shelf-open',expanded?'1':'0');paint()};
 function notify(j){alert.textContent='需要审批 · '+j.doc+'　查看 →';alert.hidden=false;alert.onclick=run(()=>open(j));if('Notification' in window && Notification.permission==='granted'){const n=new Notification('笺台 · Agent 等待审批',{body:j.doc+' · '+j.note.slice(0,70),tag:j.token});n.onclick=()=>{window.focus();run(()=>open(j))()}}}
 async function poll(){try{jobs=await request('/api/sessions');const signature=JSON.stringify(jobs);if(signature!==last){last=signature;paint()}const waiting=jobs.filter(j=>j.token);if(!waiting.length)alert.hidden=true;for(const j of waiting){const k='approval-seen:'+j.token;if(!sessionStorage.getItem(k)){sessionStorage.setItem(k,'1');notify(j)}}}catch(e){toggle.title=e.message}setTimeout(poll,2300)}paint();poll();
}
sessionShelf();

function contextActions(x,y,items){
 contextActions.dismiss?.();
 const menu=document.createElement('div');
 menu.id='contextActions';menu.tabIndex=-1;menu.setAttribute('role','menu');document.body.append(menu);
 const listeners=new AbortController(),options={capture:true,signal:listeners.signal};
 const close=()=>{listeners.abort();menu.remove();contextActions.dismiss=null};
 contextActions.dismiss=close;
 const outside=e=>{if(!menu.contains(e.target))close()};
 document.addEventListener('pointerdown',outside,options);
 // Pointer events inside an iframe do not bubble into the outer document.
 for(const frame of document.querySelectorAll('iframe')){
  try{frame.contentDocument?.addEventListener('pointerdown',close,options)}catch{}
 }
 window.addEventListener('resize',close,options);
 window.addEventListener('blur',close,{signal:listeners.signal});
 document.addEventListener('scroll',close,options);
 for(const [text,fn] of items){
  const b=actionButton(text,async()=>{close();await fn()});b.setAttribute('role','menuitem');b.tabIndex=-1;
  b.onpointermove=()=>{if(document.activeElement!==b)b.focus({preventScroll:true})};menu.append(b)
 }
 menu.style.left=Math.max(4,Math.min(x+2,innerWidth-menu.offsetWidth-4))+'px';
 menu.style.top=Math.max(4,Math.min(y+2,innerHeight-menu.offsetHeight-4))+'px';
 menu.onkeydown=e=>{
  if(e.key==='Escape'||e.key==='Tab'){close();return}
  if(e.key!=='ArrowDown'&&e.key!=='ArrowUp')return;
  e.preventDefault();const buttons=[...menu.children],i=buttons.indexOf(document.activeElement);
  buttons[(i<0?(e.key==='ArrowDown'?0:buttons.length-1):(i+(e.key==='ArrowDown'?1:-1)+buttons.length)%buttons.length)].focus({preventScroll:true})
 };
 menu.focus({preventScroll:true})
}
