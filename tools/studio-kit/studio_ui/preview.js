'use strict';
const query=new URLSearchParams(location.search),panes=[...$('diffImages').children];
let docId,versions=[],seq=0;
function current(){return versions.find(v=>v.n===+$('rightVer').value)}
async function draw(){
 const runId=++seq,v=current(),width=$('width').value,against=+$('leftVer').value,theme=$('theme').value;
 const href=route('preview',docId,v.n,{against,width,theme});history.replaceState(null,'',href);
 $('proofTitle').textContent=v.title;$('editLink').href=route('editor',docId,v.n);$('hubLink').href=route('manuscripts',docId,v.n);
 $('diffImages').style.setProperty('--proof-width',width+'px');panes[0].hidden=!against;
 $('diffStatus').textContent='正在渲染手机长图…';
 try{await Promise.all([against,v.n].map(async(n,i)=>{if(!n)return;const meta=versions.find(row=>row.n===n);const r=await post('/api/render/'+meta.article+'/'+width);if(runId===seq)panes[i].querySelector('img').src=r[theme]}));if(runId===seq)$('diffStatus').textContent=(against?'v'+against+' 与 v'+v.n+' · 同步滚动':'v'+v.n)+' · '+width+' px'+(theme==='dark'?' · Chromium 深色模拟':'')}
 catch(e){if(runId===seq)$('diffStatus').textContent=e.message}
}
async function start(){docId=query.get('doc')||(await request('/api/manuscripts'))[0]?.doc;if(!docId){$('diffStatus').textContent='暂无文稿。请先从文稿总台新建或打开一篇文章。';document.querySelector('.proofControls').hidden=true;return}
 const h=await request('/api/history/'+encodeURIComponent(docId));versions=h.versions;
 $('leftVer').add(new Option('单版预览','0'));for(const v of versions)for(const select of [$('rightVer'),$('leftVer')])select.add(new Option('v'+v.n+' · '+v.stage,v.n));
 $('rightVer').value=versions.some(v=>v.n===+query.get('v'))?query.get('v'):h.head;
 if(versions.some(v=>v.n===+query.get('against')))$('leftVer').value=query.get('against');
 if(['360','390','430'].includes(query.get('width')))$('width').value=query.get('width');
 if(query.get('theme')==='dark')$('theme').value='dark';
 for(const key of ['rightVer','leftVer','width','theme'])$(key).onchange=run(draw);
 $('desk').onclick=run(async()=>{const win=window.open('about:blank','_blank');if(!win)throw Error('请允许打开预览窗口');win.opener=null;try{win.location=(await post('/api/desk/'+current().article+'/'+$('width').value)).url}catch(e){win.close();throw e}});
 await draw()
}
panes.forEach((pane,i)=>pane.onscroll=()=>{if(panes[0].hidden)return;const other=panes[1-i],fraction=pane.scrollTop/Math.max(1,pane.scrollHeight-pane.clientHeight);const top=fraction*(other.scrollHeight-other.clientHeight);if(Math.abs(other.scrollTop-top)>2)other.scrollTop=top});
run(start)();
