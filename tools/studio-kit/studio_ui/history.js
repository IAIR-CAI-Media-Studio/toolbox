'use strict';
let activeDoc='',baseVersion=0,templateId='',templateGoods=null,requestedTemplate='',idleSave,chain=Promise.resolve(),docRows=[];
function badge(){refreshVersions().catch(e=>toast(e.message));document.getElementById('ref').textContent=activeDoc?activeDoc+' · v'+baseVersion:''}
function track(stage,force=false){
 const draft=state(),id=activeDoc;
 const action=chain.then(async()=>{
   if(id && activeDoc!==id)throw Error('当前文稿已切换');
   const v=await post('/api/checkpoint',{...draft,doc:activeDoc,parent:baseVersion,stage,force});
   activeDoc=v.doc;baseVersion=v.n;badge();history.replaceState(null,'',route('editor',v.doc,v.n));await persist();return v;
 });chain=action.catch(()=>{});return action
}
function autoStage(){clearTimeout(idleSave);idleSave=setTimeout(run(()=>track('编辑存档')),4500)}
function askAgent(template=''){requestedTemplate=template;$('agentBase').textContent=activeDoc+' · v'+baseVersion;$('agentNote').value=template?'用秀米模板 '+(templateGoods?'#'+templateGoods:templateTitle)+' 套用本稿，保留原文和配图。':'';$('submitJob').hidden=false;$('handoff').replaceChildren();$('agentDialog').showModal()}
function bindHistory(){
 for(const [id,target] of [['hubBtn','manuscripts'],['reviewMode','preview']])$(id).onclick=run(async()=>{clearTimeout(idleSave);const v=await track('离开编辑器前存档');location.assign(route(target,v.doc,v.n,{width:$('width').value}))});
 $('stageBtn').onclick=run(async()=>{const label=prompt('阶段名称');if(label?.trim()){await track(label.trim(),true);toast('已保存阶段')}});
 $('templateAgent').onclick=()=>{$('choose').close();askAgent(templateId)};
 $('submitJob').onclick=run(async()=>{const note=$('agentNote').value.trim();if(!note)throw Error('请写下修改要求');const v=await track('交给 Agent 前存档');const j=await post('/api/edit-request',{doc:v.doc,base:v.n,note,template:requestedTemplate,goods_id:requestedTemplate?templateGoods:null});agentReceipt({...j,note})});
 $('gutter').onchange=()=>{body().style.padding='0 '+$('gutter').value+'px';changed()};
 $('order').onchange=()=>{page=0;list(true)};for(const b of $('topics').children)b.onclick=()=>{$('query').value=b.textContent;page=0;list(true)};
}
