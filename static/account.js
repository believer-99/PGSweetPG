'use strict';
(() => {
  let user=null,profile=null,history=[],saved=[],queue=Promise.resolve(),ready=false,authBusy=false;
  const el=id=>document.getElementById(id);
  const call=(path,data={})=>{
    const job=queue.catch(()=>{}).then(()=>api('/api/account/'+path,data));
    queue=job.catch(()=>{});return job;
  };
  function note(message){el('account-status').textContent=message||''}
  function syncAccount(){
    el('account-guest').hidden=!!user;
    el('account-member').hidden=!user;
    el('account-open').textContent=user?(profile?.display_name||'My account'):'Sign in';
    window.dispatchEvent(new CustomEvent('pg-account-state',{detail:{signedIn:!!user}}));
    if(!user)return;
    el('account-user-email').textContent=user.email;
    el('account-name').value=profile?.display_name||'';
    el('account-remember').checked=!!profile?.remember_history;
    renderSaved();renderHistory();
  }
  function renderSaved(){
    el('account-saved-count').textContent='('+saved.length+')';
    const root=el('account-saved');root.replaceChildren();
    if(!saved.length){root.textContent='No saved stays yet.';return}
    for(const item of saved){
      const row=document.createElement('div');row.className='account-item';
      const meta=document.createElement('div'),name=document.createElement('strong'),description=document.createElement('small');
      name.textContent=item.name;description.textContent=(item.city||'')+' · '+(item.mode==='demo'?'Demo · fictional':'Open-data prospect');meta.append(name,description);
      const remove=document.createElement('button');remove.className='link';remove.textContent='Remove';
      remove.onclick=async()=>{try{await call('shortlist',{listing_id:item.listing_id,mode:item.mode,saved:false});shortlisted.delete(item.listing_id);saved=saved.filter(x=>x.listing_id!==item.listing_id);updateSavedUi();}catch(e){note(e.message)}};
      const open=document.createElement('button');open.className='outline';open.textContent='View';open.disabled=!item.listing;
      open.onclick=async()=>{if(!item.listing)return;el('account-dialog').close();p=clone(config.defaults);p.city=item.city;mode=item.mode;el('mode').value=mode;viewLimit=null;sync();await search();if(rows.some(r=>r.id===item.listing_id))focusResult(item.listing_id,true);};
      const controls=document.createElement('div');controls.className='account-buttons';controls.append(open,remove);
      row.append(meta,controls);root.append(row);
    }
  }
  function renderHistory(){
    const root=el('account-history');root.replaceChildren();
    if(!history.length){root.textContent='No saved queries yet.';return}
    for(const item of history){
      const row=document.createElement('div');row.className='account-item';
      const meta=document.createElement('div'),name=document.createElement('strong'),description=document.createElement('small');
      name.textContent=item.query;description.textContent=new Date(item.created_at).toLocaleString()+' · '+item.result_count+' matches · '+(item.mode==='demo'?'Demo':'Open data')+' · '+item.result_ids.length+' saved result IDs';
      meta.append(name,description);
      const restore=document.createElement('button');restore.className='outline';restore.textContent='Restore';
      restore.onclick=async()=>{el('account-dialog').close();el('query').value=item.query;p=clone(item.preferences);mode=item.mode;viewLimit=item.view_limit;el('mode').value=mode;sync();await search();toast('Saved search restored with current data.')};
      const remove=document.createElement('button');remove.className='link';remove.textContent='Delete';
      remove.onclick=async()=>{try{await call('history/delete',{id:item.id});history=history.filter(x=>x.id!==item.id);renderHistory();}catch(e){note(e.message)}};
      const controls=document.createElement('div');controls.className='account-buttons';controls.append(restore,remove);
      row.append(meta,controls);root.append(row);
    }
  }
  function updateSavedUi(){
    el('short-count').textContent=shortlisted.size;renderResults();if(user)renderSaved()
  }
  async function refresh({restore=false}={}){
    const state=await call('session');
    const previous=user?.id; user=state.user||null;profile=state.profile||null;history=state.history||[];saved=state.saved||[];
    if(user){
      // Do not transfer another account's or a guest's shortlist without consent.
      shortlisted=new Map(saved.filter(x=>x.listing).map(x=>[x.listing_id,x.listing]));
      updateSavedUi();
      if(restore&&profile?.preferences?.city&&config.cities[profile.preferences.city]){
        p=clone(profile.preferences);mode=profile.mode;viewLimit=null;el('mode').value=mode;sync();await search();
      }
    }else if(previous){shortlisted.clear();updateSavedUi()}
    syncAccount();
  }
  async function authenticate(path){
    if(authBusy)return;
    if(!el('account-login').reportValidity())return;
    authBusy=true;el('account-signin').disabled=true;el('account-signup').disabled=true;
    note(path==='signup'?'Creating account…':'Signing in…');
    try{
      const result=await call(path,{email:el('account-email').value,password:el('account-password').value});
      el('account-password').value='';
      if(result.confirmation_required){note('Check your email for the confirmation link, then return and sign in.');return}
      await refresh({restore:true});note('Signed in. You can now save stays and preferences.');
    }catch(e){note(e.message)}finally{authBusy=false;el('account-signin').disabled=false;el('account-signup').disabled=false}
  }
  async function updateProfile(withPreferences){
    try{
      const data={display_name:el('account-name').value,remember_history:el('account-remember').checked,mode,preferences:withPreferences?p:null};
      const result=await call('profile',data);profile=result.profile;syncAccount();note(withPreferences?'Current preferences saved.':'Account settings saved.')
    }catch(e){note(e.message)}
  }
  window.account={
    signedIn:()=>!!user,
    request:call,
    async saveListing(pg,value){
      await call('shortlist',{listing_id:pg.id,mode:pg.is_demo?'demo':'live',saved:value});
      if(value){if(!saved.some(x=>x.listing_id===pg.id))saved.unshift({listing_id:pg.id,mode:pg.is_demo?'demo':'live',name:pg.name,city:pg.city,listing:pg})}
      else saved=saved.filter(x=>x.listing_id!==pg.id);
    },
    remember(query,source){
      if(!user||!profile?.remember_history)return;
      const payload={query,source,preferences:clone(p),mode,view_limit:viewLimit};
      call('history',payload).catch(()=>toast('Search ran, but history could not be saved.'));
    }
  };
  function initAccount(){
    if(ready)return;ready=true;
    // Supabase confirmation redirects may include an auth fragment. We do not
    // consume browser tokens; the user signs in after confirmation.
    if(location.hash.includes('access_token=')||location.hash.includes('error_description='))window.history.replaceState(null,'',location.pathname+location.search);
    el('account-open').onclick=async()=>{
      if(!el('account-dialog').open)el('account-dialog').showModal();
      note('');
      if(!config?.accounts_enabled){el('account-guest').hidden=true;note('Account service is not configured yet. Guest searches remain available.');return}
      try{await refresh()}catch(e){note(e.message)}
    };
    el('account-close').onclick=()=>el('account-dialog').close();
    el('account-login').onsubmit=e=>{e.preventDefault();authenticate('login')};
    el('account-signup').onclick=()=>authenticate('signup');
    el('account-profile').onsubmit=e=>{e.preventDefault();updateProfile(false)};
    el('account-save-preferences').onclick=()=>updateProfile(true);
    el('account-logout').onclick=async()=>{
      try{
        const res=await call('logout');user=null;profile=null;history=[];saved=[];shortlisted.clear();updateSavedUi();syncAccount();
        el('query').value='';el('chat-messages').replaceChildren();p=clone(config.defaults);mode='demo';el('mode').value=mode;viewLimit=null;sync();await search();note(res.revoked?'Signed out.':'Signed out locally; provider session revocation could not be confirmed.');
      }catch(e){note(e.message)}
    };
    el('account-clear-history').onclick=async()=>{if(!confirm('Delete all saved query history?'))return;try{await call('history/delete',{id:null});history=[];renderHistory();note('History cleared.')}catch(e){note(e.message)}};
    if(config?.accounts_enabled)refresh({restore:true}).catch(()=>note('Account access unavailable. Guest search still works.'));
  }
  window.addEventListener('pg-app-ready',initAccount,{once:true});
  if(typeof config!=='undefined'&&config&&p)initAccount();
})();
