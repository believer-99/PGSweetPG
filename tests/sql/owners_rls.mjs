/* Embedded PostgreSQL integration. No real user or production writes. */
import { PGlite } from '@electric-sql/pglite';
import { readFile } from 'node:fs/promises';
import assert from 'node:assert/strict';
const db=new PGlite(),root=new URL('../../',import.meta.url);
const alice='11111111-1111-4111-8111-111111111111',bob='22222222-2222-4222-8222-222222222222',admin='33333333-3333-4333-8333-333333333333';
try{
 await db.exec(`create role anon; create role authenticated; create schema auth; create table auth.users(id uuid primary key); create function auth.uid() returns uuid language sql stable as $$ select nullif(current_setting('request.jwt.claim.sub',true),'')::uuid $$; grant usage on schema auth to anon,authenticated; grant execute on function auth.uid() to anon,authenticated; insert into auth.users values ('${alice}'),('${bob}'),('${admin}');`);
 for(const file of ['001_accounts.sql','002_contributions.sql','003_owner_listings.sql']){const s=await readFile(new URL('supabase/migrations/'+file,root),'utf8');await db.exec(s);if(file.startsWith('003'))await db.exec(s)}
 await db.query('insert into public.pg_moderators(user_id) values($1)',[admin]);
 async function as(role,user=''){await db.exec('reset role; set role '+role);await db.query("select set_config('request.jwt.claim.sub',$1,false)",[user])}
 const data={name:'Synthetic Test PG',city:'Hyderabad',area:'Madhapur',coords:[17.44,78.38],rent:8000,room_type:'double',gender:'unisex',amenities:{wifi:true},availability:true};
 const register=()=>db.query("select public.pg_register_owner('Synthetic Test Business',true)");
 const submit=async(d=data,consent=true)=>(await db.query("select public.pg_submit_owner_listing($1::jsonb,(now() at time zone 'Asia/Kolkata')::date,'Synthetic test evidence for authorization',$2) as id",[JSON.stringify(d),consent])).rows[0].id;
 const review=(id,d)=>db.query('select public.pg_review_owner_listing($1,$2,$3)',[id,d,'Synthetic independently reviewed offer']);
 const rows=()=>db.query('select listing_id,data,observed_on,approved_at from public.pg_owner_listings');
 await as('anon');assert.equal((await rows()).rows.length,0);await assert.rejects(register);await assert.rejects(()=>db.query('select * from public.pg_owner_submissions'));
 await as('authenticated',alice);await assert.rejects(()=>submit());await register();await assert.rejects(()=>submit({...data,phone:'private'}));await assert.rejects(()=>submit({...data,amenities:{bad:true}}));await assert.rejects(()=>submit(data,false));await assert.rejects(()=>submit({...data,coords:[0,0]}));
 const id=await submit();assert.equal((await rows()).rows.length,0);await assert.rejects(()=>review(id,'approve'));await assert.rejects(()=>db.query('update public.pg_owner_submissions set status=\'approved\''));
 await as('authenticated',bob);assert.equal((await db.query('select id from public.pg_owner_submissions')).rows.length,0);await assert.rejects(()=>db.query('select public.pg_withdraw_owner_listing($1)',[id]));
 await as('authenticated',admin);await register();const self=await submit();await assert.rejects(()=>review(self,'approve'));await review(self,'reject');await review(id,'approve');
 await as('anon');const published=(await rows()).rows;assert.equal(published.length,1);assert.equal(published[0].data.rent,8000);assert.equal(published[0].listing_id,'owner-'+id);
 await as('authenticated',alice);await db.query('select public.pg_withdraw_owner_listing($1)',[id]);assert.equal((await rows()).rows.length,0);
 const id2=await submit();await as('authenticated',admin);await review(id2,'approve');await review(id2,'revoke');await as('anon');assert.equal((await rows()).rows.length,0);
 console.log('PASS: owner registration, consent and typing, pending isolation, reviewer role, no self-approval, atomic publication, withdrawal and revoke');
}finally{await db.close()}
