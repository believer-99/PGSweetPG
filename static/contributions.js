'use strict';
(() => {
  const el=id=>document.getElementById(id);
  const kinds={resident:'Resident report',owner:'Owner / manager report',visit:'Property visit',public_source:'Public source'};
  const labels=()=>config?.contribution_fields||{};
  const title=k=>labels()[k]||k;
  let property=null,pinMap=null,pin=null,moderator=false,generation=0;
  const request=(path,data={})=>window.account.request('contributions/'+path,data);
  const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n};
  const button=(text,cls,action)=>{const n=node('button',text,cls);n.type='button';n.onclick=action;return n};
  const valueText=(k,v)=>v==null?'Unknown':typeof v==='boolean'?(v?'Yes':'No'):Array.isArray(v)?v.map(n=>Number(n).toFixed(5)).join(', '):['rent','deposit'].includes(k)?'₹'+Number(v).toLocaleString('en-IN'):String(v);
  const note=(id,s)=>el(id).textContent=s;
  const indiaDate=()=>new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
  function removePinMap(){if(pinMap)pinMap.remove();pinMap=null;pin=null}
  function decorate(pg,root){
    if(pg.is_demo)return;
    const section=node('section',undefined,'contribution-section');
    section.append(node('h3','Community information'));
    const entries=Object.entries(pg.contribution_evidence||{});
    if(!entries.length)section.append(node('p','No admin-reviewed community updates yet. Help fill missing or outdated information.','small muted'));
    for(const [key,f] of entries){
      const item=node('div',undefined,'contribution-fact');
      item.append(node('strong',title(key)+': '+valueText(key,f.value)),node('small',(f.stale?'Outdated report — excluded from current filters':'Admin-reviewed report')+' · '+(kinds[f.evidence_type]||'Community report')+' · observed '+f.observed_on+' · reviewed '+f.approved_at.slice(0,10),'muted'));
      section.append(item);
    }
    section.append(node('p','Reports are reviewed, not guarantees. Confirm current prices and vacancy directly with the property.','small muted'));
    section.append(button('Suggest an update','outline full',()=>open(pg)));
    root.append(section);
  }
  function open(pg){
    if(!config?.contributions_enabled){toast('Community contributions are not available yet.');return}
    if(!window.account?.signedIn()){el('detail').close();toast('Sign in to suggest property updates.');el('account-open').click();return}
    property=pg;
    note('contribution-property',pg.name+' · '+pg.city);
    el('contribution-field').replaceChildren(...Object.entries(labels()).map(([k,v])=>{const o=node('option',v);o.value=k;return o}));
    el('contribution-field').value='rent';
    el('contribution-date').value=indiaDate();el('contribution-date').max=indiaDate();
    el('contribution-evidence').value='visit';el('contribution-note').value='';note('contribution-status','');
    el('detail').close();el('contribution-dialog').showModal();renderValue();
  }
  function inputLabel(label,input){const l=node('label',label);l.append(input);return l}
  function input(id,type){const n=node('input');n.id=id;n.type=type;n.required=true;return n}
  function updatePin(lat,lon){
    if(!Number.isFinite(lat)||!Number.isFinite(lon)||Math.abs(lat)>90||Math.abs(lon)>180)return;
    if(pinMap){if(pin)pin.setLatLng([lat,lon]);else pin=L.circleMarker([lat,lon],{radius:9,color:'#b9ff61',fillOpacity:.8}).addTo(pinMap)}
  }
  function renderValue(){
    removePinMap();
    const k=el('contribution-field').value,root=el('contribution-value');root.replaceChildren();
    if(k==='coords'){
      const lat=input('contribution-lat','number'),lon=input('contribution-lon','number');
      lat.step=lon.step='any';lat.min=-90;lat.max=90;lon.min=-180;lon.max=180;
      if(property.coords){lat.value=property.coords[0];lon.value=property.coords[1]}
      const pair=node('div',undefined,'contribution-coordinate-inputs');pair.append(inputLabel('Latitude',lat),inputLabel('Longitude',lon));root.append(pair);
      root.append(node('p','Click the corrected entrance or building position on the map, or enter coordinates manually.','small muted'));
      if(window.L){
        const box=node('div',undefined,'contribution-map');box.id='contribution-map';box.setAttribute('aria-label','Pick corrected property coordinates');root.append(box);
        try{
          pinMap=L.map(box).setView(property.coords||config.cities[property.city].center,property.coords?16:12);
          L.tileLayer(config.map_tile_url,{maxZoom:19,attribution:esc(config.map_attribution)}).addTo(pinMap);
          if(property.coords)updatePin(...property.coords);
          pinMap.on('click',e=>{lat.value=e.latlng.lat.toFixed(6);lon.value=e.latlng.lng.toFixed(6);updatePin(Number(lat.value),Number(lon.value))});
          for(const n of [lat,lon])n.oninput=()=>{if(lat.value&&lon.value)updatePin(Number(lat.value),Number(lon.value))};
          requestAnimationFrame(()=>pinMap?.invalidateSize());
        }catch(e){removePinMap();box.remove()}
      }
    }else if(k==='rent'||k==='deposit'){
      const n=input('contribution-input','number');n.min=k==='rent'?500:0;n.max=1000000;n.step=1;root.append(inputLabel('Amount (₹)',n));
      if(k==='rent')root.append(node('p','Monthly rent per person; specify sharing category and what is included in your evidence.','small muted'));
    }else{
      const n=node('select');n.id='contribution-input';n.required=true;
      const opts=k==='room_type'?[['single','Single'],['double','Double sharing'],['triple','Triple sharing'],['shared','Shared']]:k==='gender'?[['men','Men'],['women','Women'],['unisex','Unisex']]:[['true','Yes'],['false','No']];
      const placeholder=node('option','Select a value');placeholder.value='';placeholder.disabled=true;placeholder.selected=true;n.append(placeholder);
      for(const [v,t] of opts){const o=node('option',t);o.value=v;n.append(o)}root.append(inputLabel('Reported value',n));
    }
  }
  async function submit(e){
    e.preventDefault();
    if(!property||!el('contribution-form').reportValidity())return;
    const field=el('contribution-field').value;
    const raw=el('contribution-input')?.value;
    const value=field==='coords'?[Number(el('contribution-lat').value),Number(el('contribution-lon').value)]:['rent','deposit'].includes(field)?Number(raw):['gender','room_type'].includes(field)?raw:raw==='true';
    const submitButton=el('contribution-submit');submitButton.disabled=true;note('contribution-status','Submitting…');
    try{
      await request('submit',{listing_id:property.id,field,value,observed_on:el('contribution-date').value,evidence_type:el('contribution-evidence').value,evidence_note:el('contribution-note').value});
      el('contribution-dialog').close();toast('Suggestion submitted. It will appear after review.');await loadMine();
    }catch(e){note('contribution-status',e.message)}finally{submitButton.disabled=false}
  }
  async function loadMine(){
    const epoch=++generation,root=el('account-contributions');
    moderator=false;el('moderation-open').hidden=true;root.replaceChildren();
    if(!window.account?.signedIn())return;
    if(!config?.contributions_enabled){root.textContent='Community submissions are not available yet.';return}
    root.textContent='Loading suggestions…';
    try{
      const result=await request('mine');
      if(epoch!==generation||!window.account.signedIn())return;
      moderator=!!result.moderator;el('moderation-open').hidden=!moderator;root.replaceChildren();
      if(!result.suggestions.length)root.textContent='No suggestions yet. Open a real listing to contribute.';
      for(const item of result.suggestions){
        const row=node('div',undefined,'contribution-fact');
        row.append(node('strong',item.listing_name+' · '+title(item.field_key)),node('small',valueText(item.field_key,item.value)+' · '+item.observed_on+' · '+item.status.toUpperCase(),'muted'));
        if(item.review_note)row.append(node('small','Review: '+item.review_note));root.append(row);
      }
    }catch(e){if(epoch===generation)root.textContent=e.message}
  }
  function reviewRow(item,root){
    const card=node('article',undefined,'review-card');
    card.append(node('h3',item.listing_name+' · '+item.city),node('strong',title(item.field_key)+': '+valueText(item.field_key,item.value)),node('p','Base: '+valueText(item.field_key,item.current_base)+' · Published: '+valueText(item.field_key,item.current_public?.value)+(item.current_public?.observed_on?' ('+item.current_public.observed_on+')':''),'small muted'),
    node('p',(kinds[item.evidence_type]||item.evidence_type)+' · observed '+item.observed_on+' · '+item.status,'small muted'),node('p',item.evidence_note,'review-evidence'));
    if(item.review_note)card.append(node('p','Review: '+item.review_note,'small'));
    if(['pending','approved'].includes(item.status)){
      const reason=node('textarea');reason.rows=2;reason.maxLength=500;reason.placeholder='Review reason (at least 5 characters)';reason.setAttribute('aria-label','Review reason');
      card.append(reason);const controls=node('div',undefined,'account-buttons');card.append(controls);
      const action=decision=>async()=>{
        if(reason.value.trim().length<5){note('moderation-status','Enter a review reason first.');reason.focus();return}
        for(const b of controls.children)b.disabled=true;
        try{await request('review',{id:item.id,decision,note:reason.value});note('moderation-status','Review recorded. Public updates may take up to 20 seconds to refresh.');await loadQueue(false);await search()}
        catch(e){note('moderation-status',e.message);for(const b of controls.children)b.disabled=false}
      };
      if(item.status==='pending')controls.append(button('Approve','primary',action('approve')),button('Reject','outline',action('reject')));
      else controls.append(button('Revoke approval','outline',action('revoke')));
    }
    root.append(card);
  }
  async function loadQueue(showStatus=true){
    if(!moderator)return;
    const root=el('moderation-queue');root.replaceChildren();if(showStatus)note('moderation-status','Loading review queue…');
    try{const data=await request('queue');if(!moderator)return;root.append(node('h3','Pending ('+data.pending.length+')'));
      if(!data.pending.length)root.append(node('p','No pending suggestions.','muted small'));
      for(const item of data.pending)reviewRow(item,root);
      root.append(node('h3','Recent reviews'));for(const item of data.reviewed)reviewRow(item,root);
      if(showStatus)note('moderation-status','');
    }catch(e){note('moderation-status',e.message)}
  }
  async function loadEntities(){
    if(!moderator)return;
    const root=el('entity-candidates');root.replaceChildren();note('moderation-status','Finding potential duplicate records…');
    try{
      const r=await request('entity-candidates');if(!moderator)return;
      root.append(node('h3','Possible duplicates ('+r.candidates.length+')'),node('p','Similarity is a heuristic, not a match probability. Decisions are recorded for research; records are not automatically merged.','small muted'));
      for(const pair of r.candidates){
        const card=node('article',undefined,'review-card');
        for(const v of [pair.left,pair.right])card.append(node('strong',v.name),node('small',v.city+' · '+v.area+' · '+v.source_kind+' · '+valueText('coords',v.coords),'muted'));
        card.append(node('p','Candidate score '+pair.score+' · name similarity '+pair.name_similarity+' · '+(pair.distance_km==null?'distance unknown':pair.distance_km+' km')+' · '+pair.evidence,'small'));
        const reason=node('textarea');reason.rows=2;reason.maxLength=500;reason.placeholder='Explain the identity evidence';reason.setAttribute('aria-label','Duplicate decision reason');
        const controls=node('div',undefined,'account-buttons');
        const act=decision=>async()=>{if(reason.value.trim().length<5){reason.focus();note('moderation-status','Enter a decision reason.');return}for(const b of controls.children)b.disabled=true;try{await request('entity-review',{left_id:pair.left.id,right_id:pair.right.id,decision,note:reason.value});card.remove();note('moderation-status','Identity decision saved; no records merged.')}catch(e){note('moderation-status',e.message);for(const b of controls.children)b.disabled=false}};
        controls.append(button('Same property','primary',act('same')),button('Different properties','outline',act('different')));card.append(reason,controls);root.append(card);
      }
      root.append(node('p',r.reviewed.length+' recent reviewed pairs.','small muted'));note('moderation-status','');
    }catch(e){note('moderation-status',e.message)}
  }
  window.contributions={decorate,open};
  el('contribution-field').onchange=renderValue;
  el('contribution-form').onsubmit=submit;
  el('contribution-close').onclick=()=>el('contribution-dialog').close();
  el('contribution-dialog').addEventListener('close',removePinMap);
  el('contribution-refresh').onclick=loadMine;
  el('moderation-open').onclick=()=>{if(!moderator)return;el('account-dialog').close();el('moderation-dialog').showModal();loadQueue()};
  el('moderation-close').onclick=()=>el('moderation-dialog').close();
  el('moderation-refresh').onclick=()=>loadQueue();
  el('entity-load').onclick=loadEntities;
  window.addEventListener('pg-account-state',e=>{if(!e.detail.signedIn){generation++;moderator=false;el('account-contributions').replaceChildren();el('moderation-open').hidden=true;el('moderation-dialog').close();el('contribution-dialog').close();el('moderation-queue').replaceChildren();el('entity-candidates').replaceChildren()}else loadMine()});
})();
