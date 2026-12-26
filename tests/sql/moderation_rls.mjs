/* Real embedded PostgreSQL checks with simulated Supabase auth.uid and roles.
   No production database or credentials. */
import { PGlite } from '@electric-sql/pglite';
import { readFile } from 'node:fs/promises';
import assert from 'node:assert/strict';
const db = new PGlite();
const root = new URL('../../', import.meta.url);
const alice='11111111-1111-4111-8111-111111111111';
const bob='22222222-2222-4222-8222-222222222222';
const admin='33333333-3333-4333-8333-333333333333';
try {
  await db.exec(`create role anon; create role authenticated;
  create schema auth; create table auth.users(id uuid primary key);
  create function auth.uid() returns uuid language sql stable as $$ select nullif(current_setting('request.jwt.claim.sub',true),'')::uuid $$;
  grant usage on schema auth to anon,authenticated;
  grant execute on function auth.uid() to anon,authenticated;
  insert into auth.users values ('${alice}'),('${bob}'),('${admin}');`);
  for(const file of ['001_accounts.sql','002_contributions.sql']){
    const sql=await readFile(new URL('supabase/migrations/'+file,root),'utf8');
    await db.exec(sql);
    if(file.startsWith('002'))await db.exec(sql); // verify idempotence
  }
  const list=(await db.query("select listing_id,city from public.pg_listing_catalog where city='Hyderabad' order by listing_id limit 2")).rows;
  assert.equal((await db.query('select count(*)::int n from public.pg_listing_catalog')).rows[0].n,582);
  const id=list[0].listing_id,id2=list[1].listing_id;
  await db.query('insert into public.pg_moderators(user_id) values($1)',[admin]);
  async function as(role,user=''){
    await db.exec('reset role; set role '+role);
    await db.query("select set_config('request.jwt.claim.sub',$1,false)",[user]);
  }
  const submit=async(field,value,day='current_date')=>(await db.query(
    `select public.pg_submit_contribution($1,$2,$3::jsonb,${day},'visit','Inspected public property and asked manager') as id`,[id,field,JSON.stringify(value)])).rows[0].id;
  const review=async(item,decision)=>db.query('select public.pg_review_contribution($1,$2,$3) as status',[item,decision,'Reviewed evidence carefully']);
  const read=()=>db.query('select listing_id,field_key,value,observed_on,evidence_type,approved_at from public.pg_listing_facts');
  await as('anon');
  assert.equal((await read()).rows.length,0);
  await assert.rejects(()=>submit('wifi',true));
  await assert.rejects(()=>db.query('select * from public.pg_contributions'));
  await as('authenticated',alice);
  assert.equal((await db.query('select public.pg_is_moderator() as m')).rows[0].m,false);
  await assert.rejects(()=>db.query('insert into public.pg_moderators(user_id) values($1)',[alice]));
  await assert.rejects(()=>db.query("insert into public.pg_listing_facts(listing_id,field_key,value,observed_on,evidence_type,contribution_id) values($1,'wifi','true',current_date,'visit',$2)",[id,alice]));
  await assert.rejects(()=>submit('coords',[0,0]));
  await assert.rejects(()=>submit('rent','5000'));
  const wifi=await submit('wifi',true);
  await assert.rejects(()=>submit('wifi',false)); // one pending per user/listing/field
  await assert.rejects(()=>review(wifi,'approve'));
  assert.equal((await read()).rows.length,0);
  const rent=await submit('rent',9000);
  await as('authenticated',bob);
  assert.equal((await db.query('select id from public.pg_contributions')).rows.length,0);
  await assert.rejects(()=>review(wifi,'approve'));
  const oldRent=await submit('rent',8000,'current_date-30');
  await as('authenticated',admin);
  assert.equal((await db.query('select public.pg_is_moderator() as m')).rows[0].m,true);
  assert.equal((await db.query('select id from public.pg_contributions')).rows.length,3);
  const self=await submit('deposit',3000);
  await assert.rejects(()=>review(self,'approve'));
  await review(self,'reject');
  await review(wifi,'approve');await review(rent,'approve');
  await assert.rejects(()=>review(oldRent,'approve')); // stale conflict can't overwrite
  await review(oldRent,'reject');
  await db.query("select public.pg_review_entity($1,$2,'different','Different premises confirmed')",[id,id2]);
  await as('anon');
  const publicRows=(await read()).rows;
  assert.equal(publicRows.length,2);
  assert.equal(publicRows.find(r=>r.field_key==='wifi').value,true);
  assert.equal(publicRows.find(r=>r.field_key==='rent').value,9000);
  await assert.rejects(()=>db.query('select contribution_id from public.pg_listing_facts'));
  await assert.rejects(()=>db.query('select * from public.pg_entity_reviews'));
  await as('authenticated',alice);
  assert.equal((await db.query('select id from public.pg_contributions')).rows.length,2);
  assert.equal((await db.query('select left_id from public.pg_entity_reviews')).rows.length,0);
  await as('authenticated',admin);
  await review(wifi,'revoke');
  await as('anon');
  assert.equal((await read()).rows.length,1);
  console.log('PASS: PostgreSQL migration, catalog, anonymous/author/moderator RLS, direct-write rejection, review atomicity, stale conflict, revocation, private entity decisions');
} finally { await db.close(); }
