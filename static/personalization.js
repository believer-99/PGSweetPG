'use strict';
(() => {
 const el=id=>document.getElementById(id), request=(path,data={})=>window.account.request('learning/'+path,data);
 let enabled=false,models=[],signedIn=false,generation=0;
 const text=(tag,val,cls)=>{const n=document.createElement(tag);n.textContent=val;if(cls)n.className=cls;return n};
 function note(s){el('learning-status').textContent=s}
 function useModel(model){
  if(!model||model.city!==p.city||model.mode!==mode){toast('Switch to the corresponding city and dataset first.');return}
  p.weights=clone(model.weights);sync();search();toast('Restored learned priorities for '+model.city+'.')
 }
 function render(){
  el('learning-panel').hidden=!config.learning_enabled;el('learning-consent').checked=enabled;el('learning-reset').disabled=!enabled||!models.length;
  const root=el('learning-models');root.replaceChildren();
  if(!enabled){root.append(text('p','Learning stays in your session unless you opt in.','small muted'));return}
  if(!models.length)root.append(text('p','Choose between two matching stays to start learning.','small muted'));
  for(const m of models){const n=text('div','','contribution-fact');n.append(text('strong',m.city+' · '+(m.mode==='demo'?'Demo (fictional)':'Real listings')),text('small',Object.entries(m.weights).map(([k,v])=>k+' '+v+'%').join(' · '),'muted'));
   const stats=m.metrics||{};n.append(text('small',(stats.comparisons||0)+' informative comparisons · pre-update predictions: static '+(stats.static_accuracy==null?'—':Math.round(stats.static_accuracy*100)+'%')+' / adaptive '+(stats.personalized_accuracy==null?'—':Math.round(stats.personalized_accuracy*100)+'%')+' (ties excluded)','muted'));
   const b=text('button','Apply to this search','outline');b.type='button';b.onclick=()=>useModel(m);n.append(b);root.append(n)}
 }
 async function load(restore=false){
  if(!window.account.signedIn()||!config.learning_enabled)return;
  const g=++generation;
  try{const data=await request('state');if(g!==generation||!window.account.signedIn())return;enabled=data.enabled;models=data.models||[];render();note('');if(restore&&enabled){const m=models.find(x=>x.city===p.city&&x.mode===mode);if(m)useModel(m)}}catch(e){if(g===generation)note(e.message)}
 }
 el('learning-consent').onchange=async()=>{const requested=el('learning-consent').checked;
  if(!requested&&!confirm('Disable learning and delete saved models and comparison events? Your saved searches and shortlist will remain.')){el('learning-consent').checked=true;return}
  el('learning-consent').disabled=true;try{await request('consent',{enabled:requested});enabled=requested;if(!requested)models=[];await load();note(requested?'Learning enabled.':'Learning disabled and saved comparison data cleared.')}catch(e){el('learning-consent').checked=enabled;note(e.message)}finally{el('learning-consent').disabled=false}
 };
 el('learning-reset').onclick=async()=>{if(!confirm('Delete all saved preference models and comparison events? This cannot be undone.'))return;try{await request('reset');models=[];await load();note('Learned priorities and comparison data deleted. Current filters are unchanged.')}catch(e){note(e.message)}};
 el('learning-refresh').onclick=()=>load();
 window.learning={async feedback(payload){if(!enabled||!window.account?.signedIn()||!config.learning_enabled)return null;const result=await request('feedback',payload);await load();return result}};
 window.addEventListener('pg-account-state',e=>{const first=e.detail.signedIn&&!signedIn;signedIn=e.detail.signedIn;if(!signedIn){enabled=false;models=[];generation++;el('learning-models').replaceChildren();el('learning-consent').checked=false;return}load(first)});
})();
