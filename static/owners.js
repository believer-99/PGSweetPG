'use strict';
(() => {
 const el=id=>document.getElementById(id), request=(path,data={})=>window.account.request('owners/'+path,data);
 const node=(tag,text,cls)=>{const n=document.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n};
 const btn=(text,cls,action)=>{const n=node('button',text,cls);n.type='button';n.onclick=action;return n};
 let map=null,marker=null,epoch=0;
 const status=s=>el('owner-status').textContent=s;
 const day=()=>new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Kolkata',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date());
 function closeMap(){if(map)map.remove();map=null;marker=null}
 function updatePin(){if(!map||!el('owner-lat').value||!el('owner-lon').value)return;const pt=[Number(el('owner-lat').value),Number(el('owner-lon').value)];if(pt.some(v=>!Number.isFinite(v))||Math.abs(pt[0])>90||Math.abs(pt[1])>180)return;if(marker)marker.setLatLng(pt);else marker=L.circleMarker(pt,{radius:9,color:'#b9ff61',fillOpacity:.8}).addTo(map)}
 function drawMap(){
  closeMap();if(!window.L||el('owner-member').hidden||!el('owner-dialog').open)return;
  try{map=L.map('owner-map').setView(config.cities[el('owner-city').value].center,12);L.tileLayer(config.map_tile_url,{maxZoom:19,attribution:esc(config.map_attribution)}).addTo(map);
   map.on('click',e=>{el('owner-lat').value=e.latlng.lat.toFixed(6);el('owner-lon').value=e.latlng.lng.toFixed(6);updatePin()});updatePin();requestAnimationFrame(()=>map?.invalidateSize())}catch(e){closeMap()}
 }
 function detail(pg,root){if(!pg.owner_evidence)return;const box=node('section',undefined,'contribution-section');box.append(node('h3','Owner offer evidence'),node('p','Observed '+pg.owner_evidence.observed_on+' · reviewed '+pg.owner_evidence.approved_at.slice(0,10),'small muted'),node('p','Self-attested owner report, independently reviewed before publishing. Rent is per person for the reported room type. Not a guarantee of availability.','small muted'));if(pg.owner_evidence.stale_fields.length)box.append(node('p','Outdated fields treated as unknown: '+pg.owner_evidence.stale_fields.map(k=>config.contribution_fields[k]||k).join(', '),'small muted'));root.append(box)}
 function formSetup(){if(el('owner-city').options.length)return;for(const city of Object.keys(config.cities)){const o=node('option',city);o.value=city;el('owner-city').append(o)}
  for(const [k,v] of Object.entries(config.amenities)){const label=node('label',v),select=node('select');select.dataset.amenity=k;for(const [val,text] of [['','Unknown'],['true','Yes'],['false','No']]){const o=node('option',text);o.value=val;select.append(o)}label.append(select);el('owner-amenities').append(label)}
  el('owner-date').value=day();el('owner-date').max=day();
 }
 function card(item){const d=item.data,box=node('article',undefined,'review-card');box.append(node('h3',d.name+' · '+d.city),node('p',d.area+' · ₹'+d.rent.toLocaleString('en-IN')+' per person/month · '+d.room_type+' · '+d.gender,'small'),node('p','Observed '+item.observed_on+' · '+item.status.toUpperCase(),'small muted'));if(item.review_note)box.append(node('p','Review: '+item.review_note,'small'));return box}
 async function loadMine(){
  const seq=++epoch;status('Loading owner workspace…');
  try{
   const r=await request('mine');if(seq!==epoch||!window.account.signedIn())return;
   el('owner-register').hidden=!!r.owner;el('owner-member').hidden=!r.owner;el('owner-mod').hidden=!r.moderator;
   if(r.owner){el('owner-business-label').textContent=r.owner.business_name;formSetup();drawMap()}
   const root=el('owner-history');root.replaceChildren();
   if(!r.submissions.length)root.append(node('p','No submissions yet.','small muted'));
   for(const item of r.submissions){const box=card(item);if(['pending','approved'].includes(item.status))box.append(btn('Withdraw','outline',async()=>{if(!confirm('Withdraw this offer? Published results will no longer show it.'))return;try{await request('withdraw',{id:item.id});await loadMine();await search()}catch(e){status(e.message)}}));root.append(box)}
   status('');
  }catch(e){if(seq===epoch)status(e.message)}
 }
 async function open(){if(!config.owners_enabled){toast('Owner listing service is not configured yet.');return}if(!window.account?.signedIn()){toast('Sign in to register as an owner.');el('account-open').click();return}
  if(el('account-dialog').open)el('account-dialog').close();if(!el('owner-dialog').open)el('owner-dialog').showModal();el('owner-register').hidden=true;el('owner-member').hidden=true;el('owner-mod').hidden=true;el('owner-review-queue').replaceChildren();await loadMine();
 }
 async function queue(){const root=el('owner-review-queue');root.replaceChildren();status('Loading owner listing queue…');try{
  const data=await request('queue');for(const [heading,items] of [['Pending',data.pending],['Recent reviews',data.reviewed]]){root.append(node('h3',heading+' ('+items.length+')'));for(const item of items){
   const d=item.data,box=card(item);box.append(node('p','Coordinates: '+d.coords.join(', ')+' · Deposit: '+(d.deposit??'Unknown')+' · Vacancy: '+(d.availability===undefined?'Unknown':d.availability?'Yes':'No'),'small muted'),node('p','Amenities: '+Object.entries(d.amenities).map(([k,v])=>(config.amenities[k]||k)+': '+(v?'Yes':'No')).join(', '),'small'),node('p',item.evidence_note,'review-evidence'));
   if(['pending','approved'].includes(item.status)){const reason=node('textarea');reason.maxLength=500;reason.rows=2;reason.placeholder='Independent verification / review reason';reason.setAttribute('aria-label','Owner review reason');box.append(reason);const controls=node('div',undefined,'account-buttons');for(const [decision,label] of item.status==='pending'?[['approve','Approve'],['reject','Reject']]:[['revoke','Revoke approval']])controls.append(btn(label,decision==='approve'?'primary':'outline',async()=>{if(reason.value.trim().length<5){status('Add a review reason.');return}for(const b of controls.children)b.disabled=true;try{await request('review',{id:item.id,decision,note:reason.value});await queue();await search()}catch(e){status(e.message);for(const b of controls.children)b.disabled=false}}));box.append(controls)}root.append(box)
  }}status('');
 }catch(e){status(e.message)}}
 el('owner-register').onsubmit=async e=>{e.preventDefault();try{await request('register',{business_name:el('owner-business').value,attested:el('owner-attest').checked});await loadMine()}catch(e){status(e.message)}};
 el('owner-submit').onsubmit=async e=>{e.preventDefault();const submit=el('owner-submit-button');submit.disabled=true;
  try{const offer={name:el('owner-name').value,area:el('owner-area').value,city:el('owner-city').value,coords:[Number(el('owner-lat').value),Number(el('owner-lon').value)],rent:Number(el('owner-rent').value),room_type:el('owner-room').value,gender:el('owner-gender').value,amenities:{}};
   if(el('owner-deposit').value!=='')offer.deposit=Number(el('owner-deposit').value);if(el('owner-availability').value)offer.availability=el('owner-availability').value==='true';for(const s of el('owner-amenities').querySelectorAll('select'))if(s.value)offer.amenities[s.dataset.amenity]=s.value==='true';
   await request('submit',{offer,observed_on:el('owner-date').value,evidence_note:el('owner-evidence').value,publish_consent:el('owner-consent').checked});el('owner-submit').reset();el('owner-date').value=day();await loadMine();status('Offer submitted for review.')
  }catch(e){status(e.message)}finally{submit.disabled=false}
 };
 el('owner-open').onclick=open;el('owner-account-open').onclick=open;el('owner-close').onclick=()=>el('owner-dialog').close();el('owner-dialog').addEventListener('close',()=>{epoch++;closeMap()});
 el('owner-refresh').onclick=loadMine;el('owner-review-load').onclick=queue;
 el('owner-city').onchange=()=>{el('owner-lat').value='';el('owner-lon').value='';drawMap()};el('owner-lat').oninput=el('owner-lon').oninput=updatePin;
 window.addEventListener('pg-app-ready',()=>{el('owner-open').hidden=!config.owners_enabled;el('owner-account-open').hidden=!config.owners_enabled;el('owner-account-note').textContent=config.owners_enabled?'':'Owner listing service is not enabled yet.'});
 window.addEventListener('pg-account-state',e=>{if(!e.detail.signedIn){epoch++;if(el('owner-dialog').open)el('owner-dialog').close();el('owner-history').replaceChildren();el('owner-review-queue').replaceChildren();el('owner-register').reset();el('owner-submit').reset()}});
 window.owners={decorate:detail};
})();
