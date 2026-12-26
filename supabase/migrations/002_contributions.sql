-- Apply after 001_accounts.sql. The catalog restricts contributions to existing real prospects.
begin;
create table if not exists public.pg_listing_catalog (
  listing_id text primary key check(char_length(listing_id) between 1 and 128),
  city text not null check(city in ('Hyderabad','Bengaluru','Gurugram','Delhi','Pune'))
);
create table if not exists public.pg_moderators (
  user_id uuid primary key references auth.users(id) on delete cascade,
  granted_at timestamptz not null default now()
);
alter table public.pg_listing_catalog enable row level security;
alter table public.pg_moderators enable row level security;
revoke all on public.pg_listing_catalog,public.pg_moderators from public,anon,authenticated;

-- Security definer reads the private allowlist, not a JWT metadata flag.
create or replace function public.pg_is_moderator() returns boolean
language sql stable security definer set search_path='' as $$
  select exists(select 1 from public.pg_moderators where user_id=(select auth.uid()));
$$;
revoke all on function public.pg_is_moderator() from public,anon;
grant execute on function public.pg_is_moderator() to authenticated;

-- Shared schema validation at the database boundary, even for direct RPC calls.
create or replace function public.pg_fact_valid(p_field text,p_value jsonb,p_city text) returns boolean
language plpgsql immutable set search_path='' as $$
declare lat numeric; lon numeric; center_lat numeric; center_lon numeric;
begin
  if p_field is null or p_value is null then return false; end if;
  if p_field in ('rent','deposit') then
    if jsonb_typeof(p_value)<>'number' then return false; end if;
    return (p_value::text)::numeric between (case when p_field='rent' then 500 else 0 end) and 1000000 and trunc((p_value::text)::numeric)=(p_value::text)::numeric;
  elsif p_field in ('wifi','ac','food','laundry','gym','attached_bath','power_backup','housekeeping','parking','flexible_curfew','workspace','kitchen','availability') then
    return jsonb_typeof(p_value)='boolean';
  elsif p_field='room_type' then
    return p_value in ('"single"'::jsonb,'"double"'::jsonb,'"triple"'::jsonb,'"shared"'::jsonb);
  elsif p_field='gender' then
    return p_value in ('"men"'::jsonb,'"women"'::jsonb,'"unisex"'::jsonb);
  elsif p_field='coords' then
    if jsonb_typeof(p_value)<>'array' or jsonb_array_length(p_value)<>2 then return false; end if;
    if jsonb_typeof(p_value->0)<>'number' or jsonb_typeof(p_value->1)<>'number' then return false; end if;
    lat=(p_value->>0)::numeric; lon=(p_value->>1)::numeric;
    case p_city
      when 'Hyderabad' then center_lat=17.44;center_lon=78.38;
      when 'Bengaluru' then center_lat=12.94;center_lon=77.65;
      when 'Gurugram' then center_lat=28.46;center_lon=77.07;
      when 'Delhi' then center_lat=28.62;center_lon=77.21;
      when 'Pune' then center_lat=18.55;center_lon=73.83;
      else return false;
    end case;
    return abs(lat-center_lat)<=0.35 and abs(lon-center_lon)<=0.35;
  end if;
  return false;
exception when others then return false;
end $$;
revoke all on function public.pg_fact_valid(text,jsonb,text) from public,anon,authenticated;

create table if not exists public.pg_contributions (
  id uuid primary key default gen_random_uuid(),
  listing_id text not null references public.pg_listing_catalog(listing_id),
  user_id uuid references auth.users(id) on delete set null,
  field_key text not null,
  value jsonb not null,
  observed_on date not null,
  evidence_type text not null check(evidence_type in ('resident','owner','visit','public_source')),
  evidence_note text not null check(char_length(evidence_note) between 10 and 1000),
  status text not null default 'pending' check(status in ('pending','approved','rejected','revoked')),
  created_at timestamptz not null default now(),
  reviewed_by uuid references auth.users(id) on delete set null,
  reviewed_at timestamptz,
  review_note text check(char_length(review_note)<=500)
);
create unique index if not exists pg_contribution_one_pending on public.pg_contributions(user_id,listing_id,field_key) where status='pending';
create index if not exists pg_contributions_status_created on public.pg_contributions(status,created_at desc);
create index if not exists pg_contributions_user_created on public.pg_contributions(user_id,created_at desc);
alter table public.pg_contributions enable row level security;
revoke all on public.pg_contributions from public,anon,authenticated;
grant select on public.pg_contributions to authenticated;
drop policy if exists pg_contribution_read on public.pg_contributions;
create policy pg_contribution_read on public.pg_contributions for select to authenticated using (user_id=(select auth.uid()) or (select public.pg_is_moderator()));

-- This is the only public overlay. Evidence notes, users and reviewer IDs stay private.
create table if not exists public.pg_listing_facts (
  listing_id text not null references public.pg_listing_catalog(listing_id),
  field_key text not null,
  value jsonb not null,
  observed_on date not null,
  evidence_type text not null,
  approved_at timestamptz not null default now(),
  contribution_id uuid not null references public.pg_contributions(id),
  primary key(listing_id,field_key)
);
alter table public.pg_listing_facts enable row level security;
revoke all on public.pg_listing_facts from public,anon,authenticated;
grant select(listing_id,field_key,value,observed_on,evidence_type,approved_at) on public.pg_listing_facts to anon,authenticated;
drop policy if exists pg_facts_public on public.pg_listing_facts;
create policy pg_facts_public on public.pg_listing_facts for select to anon,authenticated using (true);

create or replace function public.pg_submit_contribution(p_listing_id text,p_field text,p_value jsonb,p_observed_on date,p_evidence_type text,p_evidence_note text)
returns uuid language plpgsql security definer set search_path='' as $$
declare uid uuid:=auth.uid(); listing_city text; new_id uuid;
begin
  if uid is null then raise exception 'Sign in required' using errcode='42501'; end if;
  select city into listing_city from public.pg_listing_catalog where listing_id=p_listing_id;
  if listing_city is null or not public.pg_fact_valid(p_field,p_value,listing_city) then raise exception 'Invalid listing or field value' using errcode='22023'; end if;
  if p_observed_on is null or p_observed_on>(now() at time zone 'Asia/Kolkata')::date or p_observed_on<(now() at time zone 'Asia/Kolkata')::date-730 then raise exception 'Invalid observation date' using errcode='22023'; end if;
  if p_evidence_type is null or p_evidence_type not in ('resident','owner','visit','public_source') or p_evidence_note is null or char_length(trim(p_evidence_note)) not between 10 and 1000 then raise exception 'Evidence required' using errcode='22023'; end if;
  perform pg_advisory_xact_lock(hashtextextended(uid::text,0));
  if (select count(*) from public.pg_contributions where user_id=uid and status='pending')>=10
     or (select count(*) from public.pg_contributions where user_id=uid and created_at>=now()-interval '1 day')>=20 then
    raise exception 'Contribution limit reached' using errcode='22023';
  end if;
  insert into public.pg_contributions(listing_id,user_id,field_key,value,observed_on,evidence_type,evidence_note)
    values(p_listing_id,uid,p_field,p_value,p_observed_on,p_evidence_type,trim(p_evidence_note)) returning id into new_id;
  return new_id;
end $$;
revoke all on function public.pg_submit_contribution(text,text,jsonb,date,text,text) from public,anon;
grant execute on function public.pg_submit_contribution(text,text,jsonb,date,text,text) to authenticated;

create or replace function public.pg_review_contribution(p_id uuid,p_decision text,p_note text)
returns text language plpgsql security definer set search_path='' as $$
declare item public.pg_contributions%rowtype; uid uuid:=auth.uid(); existing_date date;
begin
  if uid is null or not public.pg_is_moderator() then raise exception 'Moderator required' using errcode='42501'; end if;
  if p_decision is null or p_decision not in ('approve','reject','revoke') or p_note is null or char_length(trim(p_note)) not between 5 and 500 then raise exception 'Review reason required' using errcode='22023'; end if;
  select * into item from public.pg_contributions where id=p_id for update;
  if not found then raise exception 'Suggestion not found' using errcode='22023'; end if;
  -- Serialize competing approvals for the same property field, including when no prior row exists.
  perform pg_advisory_xact_lock(hashtextextended(item.listing_id||':'||item.field_key,1));
  if p_decision='approve' then
    if item.status<>'pending' then raise exception 'Suggestion already reviewed' using errcode='22023'; end if;
    if item.user_id=uid then raise exception 'A different moderator must approve your suggestion' using errcode='42501'; end if;
    select observed_on into existing_date from public.pg_listing_facts where listing_id=item.listing_id and field_key=item.field_key;
    if existing_date is not null and existing_date>item.observed_on then raise exception 'A newer observation is already published' using errcode='22023'; end if;
    insert into public.pg_listing_facts(listing_id,field_key,value,observed_on,evidence_type,approved_at,contribution_id)
      values(item.listing_id,item.field_key,item.value,item.observed_on,item.evidence_type,now(),item.id)
      on conflict(listing_id,field_key) do update set value=excluded.value,observed_on=excluded.observed_on,evidence_type=excluded.evidence_type,approved_at=excluded.approved_at,contribution_id=excluded.contribution_id;
    update public.pg_contributions set status='approved',reviewed_by=uid,reviewed_at=now(),review_note=trim(p_note) where id=item.id;
    return 'approved';
  elsif p_decision='reject' then
    if item.status<>'pending' then raise exception 'Suggestion already reviewed' using errcode='22023'; end if;
    update public.pg_contributions set status='rejected',reviewed_by=uid,reviewed_at=now(),review_note=trim(p_note) where id=item.id;
    return 'rejected';
  else
    if item.status<>'approved' then raise exception 'Only approvals can be revoked' using errcode='22023'; end if;
    delete from public.pg_listing_facts where contribution_id=item.id;
    update public.pg_contributions set status='revoked',reviewed_by=uid,reviewed_at=now(),review_note=trim(p_note) where id=item.id;
    return 'revoked';
  end if;
end $$;
revoke all on function public.pg_review_contribution(uuid,text,text) from public,anon;
grant execute on function public.pg_review_contribution(uuid,text,text) to authenticated;

-- Review-only identity decisions: never auto-merge records or copy facts between IDs.
create table if not exists public.pg_entity_reviews (
  left_id text not null references public.pg_listing_catalog(listing_id),
  right_id text not null references public.pg_listing_catalog(listing_id),
  decision text not null check(decision in ('same','different')),
  reviewed_by uuid references auth.users(id) on delete set null,
  reviewed_at timestamptz not null default now(),
  review_note text not null check(char_length(review_note) between 5 and 500),
  primary key(left_id,right_id),
  check(left_id<right_id)
);
alter table public.pg_entity_reviews enable row level security;
revoke all on public.pg_entity_reviews from public,anon,authenticated;
grant select on public.pg_entity_reviews to authenticated;
drop policy if exists pg_entity_read on public.pg_entity_reviews;
create policy pg_entity_read on public.pg_entity_reviews for select to authenticated using ((select public.pg_is_moderator()));
create or replace function public.pg_review_entity(p_left text,p_right text,p_decision text,p_note text)
returns boolean language plpgsql security definer set search_path='' as $$
declare uid uuid:=auth.uid(); a text:=least(p_left,p_right); b text:=greatest(p_left,p_right); ca text; cb text;
begin
  if uid is null or not public.pg_is_moderator() then raise exception 'Moderator required' using errcode='42501'; end if;
  if a is null or b is null or a=b or p_decision is null or p_decision not in ('same','different') or p_note is null or char_length(trim(p_note)) not between 5 and 500 then raise exception 'Invalid identity decision' using errcode='22023'; end if;
  select city into ca from public.pg_listing_catalog where listing_id=a;
  select city into cb from public.pg_listing_catalog where listing_id=b;
  if ca is null or cb is null or ca<>cb then raise exception 'Invalid pair' using errcode='22023'; end if;
  insert into public.pg_entity_reviews(left_id,right_id,decision,reviewed_by,reviewed_at,review_note) values(a,b,p_decision,uid,now(),trim(p_note))
  on conflict(left_id,right_id) do update set decision=excluded.decision,reviewed_by=excluded.reviewed_by,reviewed_at=excluded.reviewed_at,review_note=excluded.review_note;
  return true;
end $$;
revoke all on function public.pg_review_entity(text,text,text,text) from public,anon;
grant execute on function public.pg_review_entity(text,text,text,text) to authenticated;

-- Generated from committed licensed snapshots; catalog contains IDs and cities only.
insert into public.pg_listing_catalog(listing_id,city) values
('bbmp-0057a1c41bd13225b5','Bengaluru'),
('bbmp-0109a5f200b9e42053','Bengaluru'),
('bbmp-01ded9e551a44f0932','Bengaluru'),
('bbmp-02c063fa362eb92e01','Bengaluru'),
('bbmp-03a8eaef1af571a311','Bengaluru'),
('bbmp-04fa5e3e354756d1c1','Bengaluru'),
('bbmp-0700d6f73861b11c69','Bengaluru'),
('bbmp-08481d052208ed411c','Bengaluru'),
('bbmp-093a997fcc520b1353','Bengaluru'),
('bbmp-0b4a621955656c9041','Bengaluru'),
('bbmp-0bd8b37511c3c7c1f0','Bengaluru'),
('bbmp-0bf4c3af357064c779','Bengaluru'),
('bbmp-0cefa453752e90b28e','Bengaluru'),
('bbmp-0d08ff6a25bebb5ca0','Bengaluru'),
('bbmp-0defe5ba436a985b00','Bengaluru'),
('bbmp-0df0b904e7b57e473b','Bengaluru'),
('bbmp-0f6ef8bfe050d30d58','Bengaluru'),
('bbmp-10a6879e60e67a39f3','Bengaluru'),
('bbmp-1103a11788ec1d4488','Bengaluru'),
('bbmp-128c483d9988b2ec38','Bengaluru'),
('bbmp-13372f83e6974803d7','Bengaluru'),
('bbmp-137ff820e09823769e','Bengaluru'),
('bbmp-158be272d504a3d674','Bengaluru'),
('bbmp-160f0d4fce11cf852a','Bengaluru'),
('bbmp-17c5b764d4e001fe12','Bengaluru'),
('bbmp-1877f5706bc22be32d','Bengaluru'),
('bbmp-18e7fef60285d53f91','Bengaluru'),
('bbmp-193808bc4ccd648a61','Bengaluru'),
('bbmp-195f74a837dad1e380','Bengaluru'),
('bbmp-19647272eca9fdb549','Bengaluru'),
('bbmp-1b12cf56615ece0e4d','Bengaluru'),
('bbmp-1be0b2c0e99fff15cc','Bengaluru'),
('bbmp-1e933c44443cf3edbe','Bengaluru'),
('bbmp-1f5e489cbc780d5d30','Bengaluru'),
('bbmp-1f60fda4b2316e5949','Bengaluru'),
('bbmp-2042daf0ca429e33cb','Bengaluru'),
('bbmp-209f1b661bf8a1c129','Bengaluru'),
('bbmp-218686bdee9a6d2648','Bengaluru'),
('bbmp-21e1137de1e311f3d2','Bengaluru'),
('bbmp-223d11a5346a626167','Bengaluru'),
('bbmp-22442649301a60288a','Bengaluru'),
('bbmp-2375803d1cc9401112','Bengaluru'),
('bbmp-23efa4fa6f21d47b87','Bengaluru'),
('bbmp-24a7861cb2a695e552','Bengaluru'),
('bbmp-2550401192d50e5ad4','Bengaluru'),
('bbmp-266709a4aa02d6763e','Bengaluru'),
('bbmp-26910c1bec7c5c2161','Bengaluru'),
('bbmp-2734c5dfbb672dc465','Bengaluru'),
('bbmp-274fa839ec0ea9fe85','Bengaluru'),
('bbmp-27640b8b8a259caef9','Bengaluru'),
('bbmp-27fee2a67544664e93','Bengaluru'),
('bbmp-285537ca5fceecedb1','Bengaluru'),
('bbmp-286ae6e2d48d6aee3e','Bengaluru'),
('bbmp-2935f930517a254d92','Bengaluru'),
('bbmp-29cc69d772fb60da92','Bengaluru'),
('bbmp-29d77fa657c1cea480','Bengaluru'),
('bbmp-29d8ea2a3ffd40d6e7','Bengaluru'),
('bbmp-29f7c4cec5c2bb5b44','Bengaluru'),
('bbmp-2ab94d408edb1318b8','Bengaluru'),
('bbmp-2c18f266d663caac20','Bengaluru'),
('bbmp-2e9f2aa135134ae017','Bengaluru'),
('bbmp-328e6c6effae543463','Bengaluru'),
('bbmp-3313b438c0cbedf03d','Bengaluru'),
('bbmp-37102c42289e0a89a1','Bengaluru'),
('bbmp-394b70ff131da48cd1','Bengaluru'),
('bbmp-3a075f8761721b6b83','Bengaluru'),
('bbmp-3a32bd28c6c4329440','Bengaluru'),
('bbmp-3a6549e09df8dacb10','Bengaluru'),
('bbmp-3b6be6380139d17e37','Bengaluru'),
('bbmp-3bf424452620ad7c23','Bengaluru'),
('bbmp-3e83316824c5d0988f','Bengaluru'),
('bbmp-3f03b8784a28801115','Bengaluru'),
('bbmp-400ed3a6158635da6c','Bengaluru'),
('bbmp-41fa7d544949a2874d','Bengaluru'),
('bbmp-424cbcae218e811117','Bengaluru'),
('bbmp-42e27ae3b7fe8f954c','Bengaluru'),
('bbmp-42f403df07b4d85adc','Bengaluru'),
('bbmp-434881fff99f536753','Bengaluru'),
('bbmp-456f38cf69a6ca5018','Bengaluru'),
('bbmp-475199053a5ef54fe4','Bengaluru'),
('bbmp-486a2712111136a4bb','Bengaluru'),
('bbmp-49377f9d5171e002b2','Bengaluru'),
('bbmp-4aa6dcd1017038c162','Bengaluru'),
('bbmp-4ba0ca0e6ccf25646f','Bengaluru'),
('bbmp-4bbc75cb3f1c2c5ca3','Bengaluru'),
('bbmp-4bd06339e59dc5a8f5','Bengaluru'),
('bbmp-4d5136319770479482','Bengaluru'),
('bbmp-4eea718436e70464f3','Bengaluru'),
('bbmp-4f3c683af487cf5ef9','Bengaluru'),
('bbmp-4f59fad9738286b183','Bengaluru'),
('bbmp-4f5fdaa5b25fc08e5d','Bengaluru'),
('bbmp-50cee190f94c25993e','Bengaluru'),
('bbmp-50f9cf33d03aa73087','Bengaluru'),
('bbmp-518a9a49be529e12d8','Bengaluru'),
('bbmp-51b76bbcdd9e6547ed','Bengaluru'),
('bbmp-51e3a709ff78ae03c7','Bengaluru'),
('bbmp-529823a78bf2b815e1','Bengaluru'),
('bbmp-53ac6bfdbe22c23977','Bengaluru'),
('bbmp-54ce4360e386636f67','Bengaluru'),
('bbmp-555dd22e3887e79f70','Bengaluru'),
('bbmp-5693144b29b2802e77','Bengaluru'),
('bbmp-581e8a16d2fd8715d1','Bengaluru'),
('bbmp-597842210e9538385b','Bengaluru'),
('bbmp-5b7e0280c721af1f06','Bengaluru'),
('bbmp-5c7818c4a51e8526b0','Bengaluru'),
('bbmp-5e1b2b29b479c634cd','Bengaluru'),
('bbmp-5e38431258eb564a49','Bengaluru'),
('bbmp-5ebe3021f127a2b90d','Bengaluru'),
('bbmp-5f556f6b9392c4cd7a','Bengaluru'),
('bbmp-5fb3591dda36f5148d','Bengaluru'),
('bbmp-61b795954142fcc50e','Bengaluru'),
('bbmp-61bb85de5c003ce7b4','Bengaluru'),
('bbmp-633b125e027474d464','Bengaluru'),
('bbmp-63a38950ae6f238c37','Bengaluru'),
('bbmp-644a3c6668d68428a3','Bengaluru'),
('bbmp-6627cbc65ffa0f3ca7','Bengaluru'),
('bbmp-66a5d9c776b3faf679','Bengaluru'),
('bbmp-6746066c112eee5365','Bengaluru'),
('bbmp-69e4f16b0da2f0546f','Bengaluru'),
('bbmp-69fb46e268003a6875','Bengaluru'),
('bbmp-6bb1551e8af654a41c','Bengaluru'),
('bbmp-6d21e859ecb6f2bf68','Bengaluru'),
('bbmp-6dd871614965399870','Bengaluru'),
('bbmp-707c81b64d96017a18','Bengaluru'),
('bbmp-70959abd05a9646118','Bengaluru'),
('bbmp-72019ae902814c78c5','Bengaluru'),
('bbmp-72a129820b8a12f499','Bengaluru'),
('bbmp-751b2d1b2c84d009d8','Bengaluru'),
('bbmp-7552717fdbe87ce392','Bengaluru'),
('bbmp-793e21c4c1a47cf52b','Bengaluru'),
('bbmp-79803fd830f39be63c','Bengaluru'),
('bbmp-79b79076afba2ea45e','Bengaluru'),
('bbmp-7a08e3657ebcb0182c','Bengaluru'),
('bbmp-7a586256919831af2c','Bengaluru'),
('bbmp-7af46c3befe30e0eef','Bengaluru'),
('bbmp-7b051082d04a730342','Bengaluru'),
('bbmp-7c0ee84cf576a7b220','Bengaluru'),
('bbmp-7c7904c40eacd4e537','Bengaluru'),
('bbmp-7caa093a74284a1bcc','Bengaluru'),
('bbmp-7e281053efd0cd99cb','Bengaluru'),
('bbmp-7f1890d63f67dd9907','Bengaluru'),
('bbmp-7f78733c9df7c53159','Bengaluru'),
('bbmp-7f9b5e1b8efc3dd1aa','Bengaluru'),
('bbmp-82657b456b48672c97','Bengaluru'),
('bbmp-826ad796160fb00c3b','Bengaluru'),
('bbmp-827d4a5007fabcfbab','Bengaluru'),
('bbmp-829a0be355fbc9cf39','Bengaluru'),
('bbmp-83d354a94fedc8c6d8','Bengaluru'),
('bbmp-84cbf7d91e20e76052','Bengaluru'),
('bbmp-84f5637d21be1770fc','Bengaluru'),
('bbmp-8720f3b4aaa6e30c43','Bengaluru'),
('bbmp-8830c875aa4ea379f9','Bengaluru'),
('bbmp-88d6cd396fcff085ff','Bengaluru'),
('bbmp-8974ccdbd728af4ee6','Bengaluru'),
('bbmp-8aa62d18eb74742c20','Bengaluru'),
('bbmp-8bb6c9ccac5505d9a1','Bengaluru'),
('bbmp-8c7dc10cef0b44fea0','Bengaluru'),
('bbmp-8d4a00046d4bb8ea0d','Bengaluru'),
('bbmp-8d95b35016baaedcd9','Bengaluru'),
('bbmp-8e2bd14f326bc751ca','Bengaluru'),
('bbmp-8f856e00ed96ff52e1','Bengaluru'),
('bbmp-9092104aba49bac9ce','Bengaluru'),
('bbmp-92b50c42002c267e7c','Bengaluru'),
('bbmp-933adb5154f5cb5d03','Bengaluru'),
('bbmp-9380590e09e9ac8c4f','Bengaluru'),
('bbmp-9393f62ac4ad4d8c05','Bengaluru'),
('bbmp-93da11180921ba2e58','Bengaluru'),
('bbmp-94839f58b07cc88a87','Bengaluru'),
('bbmp-9543f743866e82ca3a','Bengaluru'),
('bbmp-9722691def395dd398','Bengaluru'),
('bbmp-972bc841366460c078','Bengaluru'),
('bbmp-97c2d9c29c4cf155d3','Bengaluru'),
('bbmp-9bf85c25f9fc8757f0','Bengaluru'),
('bbmp-9c0770afc1897b6842','Bengaluru'),
('bbmp-9c9a69df87c8b7999e','Bengaluru'),
('bbmp-9d46fbb122aa98ea28','Bengaluru'),
('bbmp-9f2cb1173795927c49','Bengaluru'),
('bbmp-a07885ccf582bcf160','Bengaluru'),
('bbmp-a07b6354e3a09a9d83','Bengaluru'),
('bbmp-a08e720da333d7466f','Bengaluru'),
('bbmp-a23f821cda1dff61d8','Bengaluru'),
('bbmp-a2e3254039236b1e7c','Bengaluru'),
('bbmp-a3b3646191e3d07db0','Bengaluru'),
('bbmp-a4142b4d1907721be3','Bengaluru'),
('bbmp-a432533b90999da767','Bengaluru'),
('bbmp-a45090fcb877d053ef','Bengaluru'),
('bbmp-a540a989456a19612a','Bengaluru'),
('bbmp-a637b5f5e38a498c21','Bengaluru'),
('bbmp-a6809cbcf8404658f5','Bengaluru'),
('bbmp-a85152d83ea8139606','Bengaluru'),
('bbmp-aa3cfdf28e048f4c20','Bengaluru'),
('bbmp-aca2d97b12c279c828','Bengaluru'),
('bbmp-ad07e45685763fc0d2','Bengaluru'),
('bbmp-ad3a1ce7b59a3847de','Bengaluru'),
('bbmp-ade3583f823687b609','Bengaluru'),
('bbmp-af3bdf6f18504c4f84','Bengaluru'),
('bbmp-b0649f9a4e222bf23e','Bengaluru'),
('bbmp-b08c4c5a0ba8781a61','Bengaluru'),
('bbmp-b1808e3bacbd80b60b','Bengaluru'),
('bbmp-b1e36327779700be9f','Bengaluru'),
('bbmp-b377825e17186ec9b2','Bengaluru'),
('bbmp-b41c9b532a5fec8d71','Bengaluru'),
('bbmp-b4b34598368ede3456','Bengaluru'),
('bbmp-b4cc9c24a55627c031','Bengaluru'),
('bbmp-b4cce0aa12e7844184','Bengaluru'),
('bbmp-b6adfab566491d08fa','Bengaluru'),
('bbmp-b898e0fb376ba164ed','Bengaluru'),
('bbmp-b8bdd8cb0ec2f1673d','Bengaluru'),
('bbmp-b8c6d9a482b249efe9','Bengaluru'),
('bbmp-b94604c79578d6961d','Bengaluru'),
('bbmp-bb06211d338c7b8639','Bengaluru'),
('bbmp-bb96a9ffc7ff58216a','Bengaluru'),
('bbmp-bbbc229c3057318ec8','Bengaluru'),
('bbmp-bf9219e12c0a6a4ab2','Bengaluru'),
('bbmp-bfcc3df89a8f4edad5','Bengaluru'),
('bbmp-c0bdfe78e0b24c25fd','Bengaluru'),
('bbmp-c1a8b2fda87a70de5c','Bengaluru'),
('bbmp-c228e3361d77078940','Bengaluru'),
('bbmp-c275003860d5ee6d8a','Bengaluru'),
('bbmp-c34a9860771d8a3d70','Bengaluru'),
('bbmp-c4564787c950f1838e','Bengaluru'),
('bbmp-c4582ea9c4a0c8c114','Bengaluru'),
('bbmp-c5b9b678c5a97e56dc','Bengaluru'),
('bbmp-c5e208c09274608e23','Bengaluru'),
('bbmp-c5ef976154ee9e532b','Bengaluru'),
('bbmp-c5ff87dad7202fe06b','Bengaluru'),
('bbmp-c60ba968cfb4f3f21c','Bengaluru'),
('bbmp-c83c7c9f15f6497e3e','Bengaluru'),
('bbmp-c87e9bde6a84e644e0','Bengaluru'),
('bbmp-c8e2fef2ee60b6b022','Bengaluru'),
('bbmp-c9f699f29be6d165fd','Bengaluru'),
('bbmp-ca0f4d7359ea828b6e','Bengaluru'),
('bbmp-cb62bd02608b65be82','Bengaluru'),
('bbmp-cb9fbab2bb2836d1b0','Bengaluru'),
('bbmp-cbd178c51499675dea','Bengaluru'),
('bbmp-cc50ada15d168fa75c','Bengaluru'),
('bbmp-cd0792934505117e5b','Bengaluru'),
('bbmp-cd72ffc15bf5bda892','Bengaluru'),
('bbmp-ce0efec70daf8766e6','Bengaluru'),
('bbmp-ceb9f0dbf9a1cbeec0','Bengaluru'),
('bbmp-cff5fa88c00b9b7073','Bengaluru'),
('bbmp-d0b27ce4eb52a00c03','Bengaluru'),
('bbmp-d2744353aab270e17f','Bengaluru'),
('bbmp-d37ff75edd4d242f0a','Bengaluru'),
('bbmp-d4919936888445b0b3','Bengaluru'),
('bbmp-d602766b807c75847d','Bengaluru'),
('bbmp-d619be5b37b9cbaa1e','Bengaluru'),
('bbmp-d66d2c8e595eae38ce','Bengaluru'),
('bbmp-d85b55519aef682069','Bengaluru'),
('bbmp-d89fa4a1c58e953b4b','Bengaluru'),
('bbmp-d8e5279366317a6536','Bengaluru'),
('bbmp-d91dc7a1190bf78192','Bengaluru'),
('bbmp-da07c6d5dccb8e7f18','Bengaluru'),
('bbmp-da4550a1f7b66d0bca','Bengaluru'),
('bbmp-daf33abf6652e2e64d','Bengaluru'),
('bbmp-db25634e60c5ee8347','Bengaluru'),
('bbmp-dce86182e924854fe5','Bengaluru'),
('bbmp-dd4aa50f521ed08dc3','Bengaluru'),
('bbmp-def7d5a072270776e7','Bengaluru'),
('bbmp-df218dd88aa9764e95','Bengaluru'),
('bbmp-dfe1ac3472e14303bd','Bengaluru'),
('bbmp-e1d54878819d7a3143','Bengaluru'),
('bbmp-e283c59ef2aa3590f3','Bengaluru'),
('bbmp-e32dc4bdc6da5b0630','Bengaluru'),
('bbmp-e34564aa9ffd475d85','Bengaluru'),
('bbmp-e40b541bd6a72d9cdc','Bengaluru'),
('bbmp-e503894d016a8d09d2','Bengaluru'),
('bbmp-e579c786eb871e42bc','Bengaluru'),
('bbmp-e60ca398ecd78bc62d','Bengaluru'),
('bbmp-e76414b9cb22815d87','Bengaluru'),
('bbmp-e86f2bda0613f34c7e','Bengaluru'),
('bbmp-e95f822128d61ba9fe','Bengaluru'),
('bbmp-e961fb32bd842ac981','Bengaluru'),
('bbmp-e9bf9ff3456d36aecc','Bengaluru'),
('bbmp-eaefbef654748ebafe','Bengaluru'),
('bbmp-eb9658c21967f66345','Bengaluru'),
('bbmp-effd2927f04540fcdc','Bengaluru'),
('bbmp-f00bcf22485351b487','Bengaluru'),
('bbmp-f0dcc24e92affa9ecd','Bengaluru'),
('bbmp-f11d61af83f091c71d','Bengaluru'),
('bbmp-f1e306f23c7f43eb97','Bengaluru'),
('bbmp-f2d3d55d25ee9fa1cc','Bengaluru'),
('bbmp-f2f251e5f6b81080ed','Bengaluru'),
('bbmp-f3c3d673a01d3e69fb','Bengaluru'),
('bbmp-f49f159f83ddc47cbb','Bengaluru'),
('bbmp-f4c38f060e2dbc35eb','Bengaluru'),
('bbmp-f52c11d0bee867a3df','Bengaluru'),
('bbmp-f6195e9b31c32f73c3','Bengaluru'),
('bbmp-f652bd57dbba8115fb','Bengaluru'),
('bbmp-f68660966d25bc8f74','Bengaluru'),
('bbmp-f70e52ce1cf9a279d3','Bengaluru'),
('bbmp-f86b5ba2508cbfd8ce','Bengaluru'),
('bbmp-f89a32577a877e48b9','Bengaluru'),
('bbmp-f94c652f74ef736874','Bengaluru'),
('bbmp-fa0aaece14dcf69ea3','Bengaluru'),
('bbmp-fba3e4576a96343b0b','Bengaluru'),
('bbmp-fe90ed2b63e415454b','Bengaluru'),
('bbmp-fecd6b33cc9275c86f','Bengaluru'),
('bbmp-ff760dd98f4fe5ac8c','Bengaluru'),
('bbmp-ff79d3b15b84b5b626','Bengaluru'),
('osm-node-10109541439','Bengaluru'),
('osm-node-10111815203','Bengaluru'),
('osm-node-10171328856','Hyderabad'),
('osm-node-10280145241','Hyderabad'),
('osm-node-10651168095','Bengaluru'),
('osm-node-10676226621','Bengaluru'),
('osm-node-10679726295','Pune'),
('osm-node-10716452957','Pune'),
('osm-node-10716466035','Pune'),
('osm-node-10719499933','Bengaluru'),
('osm-node-10725397639','Pune'),
('osm-node-10727010717','Pune'),
('osm-node-10727277995','Pune'),
('osm-node-10727278001','Pune'),
('osm-node-10727278002','Pune'),
('osm-node-10727278003','Pune'),
('osm-node-10727278004','Pune'),
('osm-node-10814735751','Bengaluru'),
('osm-node-10814735752','Bengaluru'),
('osm-node-11003390004','Bengaluru'),
('osm-node-11124379987','Pune'),
('osm-node-11126426277','Pune'),
('osm-node-11126428647','Pune'),
('osm-node-11153257896','Bengaluru'),
('osm-node-11192491326','Bengaluru'),
('osm-node-11192491327','Bengaluru'),
('osm-node-11193554734','Bengaluru'),
('osm-node-11215970326','Delhi'),
('osm-node-11259898775','Bengaluru'),
('osm-node-11287892332','Bengaluru'),
('osm-node-11290812038','Bengaluru'),
('osm-node-11296660892','Bengaluru'),
('osm-node-11308977985','Bengaluru'),
('osm-node-11308977987','Bengaluru'),
('osm-node-11473008553','Pune'),
('osm-node-11591554872','Gurugram'),
('osm-node-11630772964','Bengaluru'),
('osm-node-11640105922','Bengaluru'),
('osm-node-11683483664','Bengaluru'),
('osm-node-11683483666','Bengaluru'),
('osm-node-11736399716','Hyderabad'),
('osm-node-11799139354','Bengaluru'),
('osm-node-11832800806','Bengaluru'),
('osm-node-11832800811','Bengaluru'),
('osm-node-11887025469','Bengaluru'),
('osm-node-11902799314','Gurugram'),
('osm-node-11949214777','Delhi'),
('osm-node-11949340991','Bengaluru'),
('osm-node-12088166849','Bengaluru'),
('osm-node-12247876727','Bengaluru'),
('osm-node-12422411570','Pune'),
('osm-node-12541209973','Bengaluru'),
('osm-node-12617079068','Bengaluru'),
('osm-node-12617333252','Hyderabad'),
('osm-node-12722732802','Pune'),
('osm-node-12863148712','Pune'),
('osm-node-12863148733','Pune'),
('osm-node-12901421216','Bengaluru'),
('osm-node-12955879002','Bengaluru'),
('osm-node-12965773686','Bengaluru'),
('osm-node-12972935993','Bengaluru'),
('osm-node-12974539402','Pune'),
('osm-node-13002028016','Delhi'),
('osm-node-13070773911','Bengaluru'),
('osm-node-13076291755','Bengaluru'),
('osm-node-13088335494','Hyderabad'),
('osm-node-13128777127','Bengaluru'),
('osm-node-13198389307','Bengaluru'),
('osm-node-13257879655','Bengaluru'),
('osm-node-13287712043','Hyderabad'),
('osm-node-13287712044','Hyderabad'),
('osm-node-13287712045','Hyderabad'),
('osm-node-13287712046','Hyderabad'),
('osm-node-13326178069','Bengaluru'),
('osm-node-13357278877','Bengaluru'),
('osm-node-13358927234','Bengaluru'),
('osm-node-13407014166','Bengaluru'),
('osm-node-13455859202','Gurugram'),
('osm-node-13455865501','Gurugram'),
('osm-node-13455906401','Gurugram'),
('osm-node-13495888435','Bengaluru'),
('osm-node-13519341929','Pune'),
('osm-node-13586188501','Gurugram'),
('osm-node-13690167801','Bengaluru'),
('osm-node-13760327101','Gurugram'),
('osm-node-13903511907','Hyderabad'),
('osm-node-13913776912','Bengaluru'),
('osm-node-13924497301','Bengaluru'),
('osm-node-13965391461','Hyderabad'),
('osm-node-13965391462','Hyderabad'),
('osm-node-13982374808','Pune'),
('osm-node-13983781392','Pune'),
('osm-node-14069055404','Pune'),
('osm-node-14100954479','Delhi'),
('osm-node-14177876301','Bengaluru'),
('osm-node-14201761440','Bengaluru'),
('osm-node-14201768570','Bengaluru'),
('osm-node-14257202102','Bengaluru'),
('osm-node-14356629208','Bengaluru'),
('osm-node-14394534797','Bengaluru'),
('osm-node-14492781893','Hyderabad'),
('osm-node-1471128634','Bengaluru'),
('osm-node-1473330362','Bengaluru'),
('osm-node-3355277905','Bengaluru'),
('osm-node-3787802863','Bengaluru'),
('osm-node-3803124367','Bengaluru'),
('osm-node-4324604192','Bengaluru'),
('osm-node-4371004691','Bengaluru'),
('osm-node-4373986291','Bengaluru'),
('osm-node-4443775288','Bengaluru'),
('osm-node-4445059635','Bengaluru'),
('osm-node-4447114330','Bengaluru'),
('osm-node-4665107093','Bengaluru'),
('osm-node-4666617189','Bengaluru'),
('osm-node-4922958070','Bengaluru'),
('osm-node-4970242326','Bengaluru'),
('osm-node-4987340121','Hyderabad'),
('osm-node-5519033258','Pune'),
('osm-node-5519033983','Pune'),
('osm-node-5524162719','Bengaluru'),
('osm-node-5571222372','Bengaluru'),
('osm-node-5637731592','Hyderabad'),
('osm-node-5643902791','Bengaluru'),
('osm-node-6137642777','Bengaluru'),
('osm-node-6140340436','Bengaluru'),
('osm-node-6313710085','Bengaluru'),
('osm-node-6336817029','Bengaluru'),
('osm-node-6347782781','Bengaluru'),
('osm-node-6761308188','Bengaluru'),
('osm-node-6795635866','Bengaluru'),
('osm-node-7021303613','Hyderabad'),
('osm-node-7021303637','Hyderabad'),
('osm-node-7021303645','Hyderabad'),
('osm-node-7021303646','Hyderabad'),
('osm-node-7021303653','Hyderabad'),
('osm-node-7021303660','Hyderabad'),
('osm-node-7021303661','Hyderabad'),
('osm-node-7025820789','Hyderabad'),
('osm-node-7025820794','Hyderabad'),
('osm-node-7025820795','Hyderabad'),
('osm-node-7025820800','Hyderabad'),
('osm-node-7025820895','Hyderabad'),
('osm-node-7025820896','Hyderabad'),
('osm-node-7164365775','Bengaluru'),
('osm-node-8288379217','Bengaluru'),
('osm-node-9884929791','Bengaluru'),
('osm-node-9920707822','Bengaluru'),
('osm-node-9920825258','Bengaluru'),
('osm-node-9934208905','Bengaluru'),
('osm-node-9947832266','Bengaluru'),
('osm-node-9949731459','Bengaluru'),
('osm-node-9952811071','Bengaluru'),
('osm-node-9961691817','Bengaluru'),
('osm-node-9977771293','Bengaluru'),
('osm-node-9981114384','Bengaluru'),
('osm-node-9981114386','Bengaluru'),
('osm-way-1061038563','Bengaluru'),
('osm-way-1066848427','Bengaluru'),
('osm-way-1070107466','Bengaluru'),
('osm-way-1070818636','Bengaluru'),
('osm-way-1072561557','Bengaluru'),
('osm-way-1076883034','Bengaluru'),
('osm-way-1078000864','Bengaluru'),
('osm-way-1078000865','Bengaluru'),
('osm-way-1083556566','Bengaluru'),
('osm-way-1083556568','Bengaluru'),
('osm-way-1102153950','Bengaluru'),
('osm-way-1112792865','Hyderabad'),
('osm-way-1121455992','Bengaluru'),
('osm-way-1135846638','Bengaluru'),
('osm-way-1135846639','Bengaluru'),
('osm-way-1135846645','Bengaluru'),
('osm-way-1135846648','Bengaluru'),
('osm-way-1153852669','Bengaluru'),
('osm-way-1162002503','Pune'),
('osm-way-1162003924','Pune'),
('osm-way-1193082970','Bengaluru'),
('osm-way-1206213173','Pune'),
('osm-way-1206567734','Bengaluru'),
('osm-way-1210965478','Gurugram'),
('osm-way-1212554480','Bengaluru'),
('osm-way-1212554487','Bengaluru'),
('osm-way-1212554488','Bengaluru'),
('osm-way-1212554504','Bengaluru'),
('osm-way-1212566051','Bengaluru'),
('osm-way-1212566058','Bengaluru'),
('osm-way-1219342632','Bengaluru'),
('osm-way-1219342633','Bengaluru'),
('osm-way-1219342652','Bengaluru'),
('osm-way-1219342654','Bengaluru'),
('osm-way-1219342655','Bengaluru'),
('osm-way-1224938008','Bengaluru'),
('osm-way-1227075554','Bengaluru'),
('osm-way-1257687963','Bengaluru'),
('osm-way-1257688044','Bengaluru'),
('osm-way-1257688050','Bengaluru'),
('osm-way-1270575612','Bengaluru'),
('osm-way-1274352559','Bengaluru'),
('osm-way-1293357386','Hyderabad'),
('osm-way-1293357907','Hyderabad'),
('osm-way-1344974273','Bengaluru'),
('osm-way-1345388579','Bengaluru'),
('osm-way-1365977756','Bengaluru'),
('osm-way-1366166764','Bengaluru'),
('osm-way-1366554284','Bengaluru'),
('osm-way-1366567527','Bengaluru'),
('osm-way-1366762774','Bengaluru'),
('osm-way-1366762775','Bengaluru'),
('osm-way-1366762776','Bengaluru'),
('osm-way-1368219742','Bengaluru'),
('osm-way-1368377112','Bengaluru'),
('osm-way-1368613054','Pune'),
('osm-way-1371158696','Bengaluru'),
('osm-way-1389330214','Pune'),
('osm-way-1409279338','Delhi'),
('osm-way-1409659862','Delhi'),
('osm-way-1422986150','Hyderabad'),
('osm-way-1427506912','Hyderabad'),
('osm-way-1428273233','Bengaluru'),
('osm-way-1447168047','Bengaluru'),
('osm-way-1459444520','Pune'),
('osm-way-1463398564','Hyderabad'),
('osm-way-1464903977','Bengaluru'),
('osm-way-1464903979','Bengaluru'),
('osm-way-1464903980','Bengaluru'),
('osm-way-1467687772','Pune'),
('osm-way-151993474','Gurugram'),
('osm-way-1586357090','Hyderabad'),
('osm-way-255762670','Bengaluru'),
('osm-way-308857573','Bengaluru'),
('osm-way-313857486','Bengaluru'),
('osm-way-335370071','Bengaluru'),
('osm-way-335370078','Bengaluru'),
('osm-way-343463290','Hyderabad'),
('osm-way-346740199','Bengaluru'),
('osm-way-346770778','Bengaluru'),
('osm-way-346770817','Bengaluru'),
('osm-way-346778796','Bengaluru'),
('osm-way-346821556','Bengaluru'),
('osm-way-346821913','Bengaluru'),
('osm-way-346829621','Bengaluru'),
('osm-way-347066689','Bengaluru'),
('osm-way-347066917','Bengaluru'),
('osm-way-347066985','Bengaluru'),
('osm-way-347187700','Bengaluru'),
('osm-way-347552626','Bengaluru'),
('osm-way-348106832','Bengaluru'),
('osm-way-348107359','Bengaluru'),
('osm-way-348124176','Bengaluru'),
('osm-way-348140608','Bengaluru'),
('osm-way-348169804','Bengaluru'),
('osm-way-348182237','Bengaluru'),
('osm-way-348199722','Bengaluru'),
('osm-way-348233966','Gurugram'),
('osm-way-348465996','Bengaluru'),
('osm-way-348576007','Bengaluru'),
('osm-way-348949554','Bengaluru'),
('osm-way-349818173','Gurugram'),
('osm-way-356020010','Hyderabad'),
('osm-way-356020267','Hyderabad'),
('osm-way-356201493','Hyderabad'),
('osm-way-356421266','Hyderabad'),
('osm-way-359543677','Pune'),
('osm-way-359699881','Pune'),
('osm-way-359706224','Pune'),
('osm-way-359751924','Pune'),
('osm-way-413247256','Hyderabad'),
('osm-way-416924152','Hyderabad'),
('osm-way-418558568','Gurugram'),
('osm-way-523278287','Hyderabad'),
('osm-way-530606743','Bengaluru'),
('osm-way-543840927','Hyderabad'),
('osm-way-568255056','Hyderabad'),
('osm-way-609993410','Bengaluru'),
('osm-way-609993412','Bengaluru'),
('osm-way-631843144','Hyderabad'),
('osm-way-631843145','Hyderabad'),
('osm-way-632251672','Hyderabad'),
('osm-way-644975128','Hyderabad'),
('osm-way-753867330','Hyderabad'),
('osm-way-782089146','Bengaluru'),
('osm-way-970799069','Bengaluru')
on conflict(listing_id) do update set city=excluded.city;
commit;
