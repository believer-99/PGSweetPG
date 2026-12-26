import { PGlite } from '@electric-sql/pglite';
import { readFile } from 'node:fs/promises';
import assert from 'node:assert/strict';
const db=new PGlite(),root=new URL('../../',import.meta.url);
const alice='11111111-1111-4111-8111-111111111111',bob='22222222-2222-4222-8222-222222222222',ev='11111111-1111-4111-8111-111111111222',ev2='11111111-1111-4111-8111-111111111333';
try{
 await db.exec(`create role anon; create role authenticated; create schema auth; create table auth.users(id uuid primary key); create function auth.uid() returns uuid language sql stable as $$ select nullif(current_setting('request.jwt.claim.sub',true),'')::uuid $$; grant usage on schema auth to anon,authenticated; grant execute on function auth.uid() to anon,authenticated; insert into auth.users values ('${alice}'),('${bob}');`);
 for(const file of ['001_accounts.sql','002_contributions.sql','003_owner_listings.sql','004_personalization.sql']){const s=await readFile(new URL('supabase/migrations/'+file,root),'utf8');await db.exec(s);if(file.startsWith('004'))await db.exec(s)}
 async function as(role,user=''){await db.exec('reset role; set role '+role);await db.query("select set_config('request.jwt.claim.sub',$1,false)",[user])}
 const consent=b=>db.query('select public.pg_set_learning_consent($1)',[b]);
 const weights={rent:40,distance:30,amenities:10,lifestyle:10,confidence:10};
 const record=(id=ev,revision=0,mode='demo',w=weights)=>db.query("select public.pg_save_learning_event($1,'Hyderabad',$2,'a','b','{\"rent\":0.2,\"confidence\":-0.1}'::jsonb,$3::jsonb,$4,true,false) as r",[id,mode,JSON.stringify(w),revision]);
 await as('anon');assert.equal((await db.query('select public.pg_learning_available() as a')).rows[0].a,true);await assert.rejects(()=>consent(true));await assert.rejects(()=>db.query('select * from public.pg_learning_models'));
 await as('authenticated',alice);await assert.rejects(record);await consent(true);await assert.rejects(()=>record(ev,0,'demo',{...weights,rent:999}));assert.equal((await record()).rows[0].r,1);assert.equal((await record()).rows[0].r,1);await assert.rejects(()=>record(ev2,0));assert.equal((await record(ev2,0,'live')).rows[0].r,1);
 await assert.rejects(()=>db.query('delete from public.pg_learning_models'));
 assert.equal((await db.query('select revision from public.pg_learning_models')).rows.length,2);
 assert.equal((await db.query('select event_id from public.pg_learning_events')).rows.length,2);
 await as('authenticated',bob);assert.equal((await db.query('select * from public.pg_learning_events')).rows.length,0);assert.equal((await db.query('select * from public.pg_learning_models')).rows.length,0);
 await as('authenticated',alice);await consent(false);assert.equal((await db.query('select * from public.pg_learning_events')).rows.length,0);assert.equal((await db.query('select * from public.pg_learning_models')).rows.length,0);await assert.rejects(record);
 console.log('PASS: opt-in only, typed weights, idempotent events, optimistic revision, demo/live isolation, private per-user events and consent deletion');
}finally{await db.close()}
