-- Apply after 002_contributions.sql. Self-registration is not owner verification.
begin;
create table if not exists public.pg_owner_profiles (
 user_id uuid primary key references auth.users(id) on delete cascade,
 business_name text not null check(char_length(business_name) between 2 and 100),
 registered_at timestamptz not null default now()
);
create table if not exists public.pg_owner_submissions (
 id uuid primary key default gen_random_uuid(),
 user_id uuid references auth.users(id) on delete set null,
 data jsonb not null,
 observed_on date not null,
 evidence_note text not null check(char_length(evidence_note) between 10 and 1000),
 status text not null default 'pending' check(status in ('pending','approved','rejected','revoked','withdrawn')),
 created_at timestamptz not null default now(),
 reviewed_by uuid references auth.users(id) on delete set null,
 reviewed_at timestamptz,
 review_note text check(char_length(review_note)<=500)
);
create index if not exists pg_owner_submissions_user_created on public.pg_owner_submissions(user_id,created_at desc);
create index if not exists pg_owner_submissions_status_created on public.pg_owner_submissions(status,created_at);
create table if not exists public.pg_owner_listings (
 listing_id text primary key references public.pg_listing_catalog(listing_id),
 data jsonb not null,
 observed_on date not null,
 approved_at timestamptz not null default now()
);
alter table public.pg_owner_profiles enable row level security;
alter table public.pg_owner_submissions enable row level security;
alter table public.pg_owner_listings enable row level security;
revoke all on public.pg_owner_profiles,public.pg_owner_submissions,public.pg_owner_listings from public,anon,authenticated;
grant select on public.pg_owner_profiles,public.pg_owner_submissions to authenticated;
grant select(listing_id,data,observed_on,approved_at) on public.pg_owner_listings to anon,authenticated;
drop policy if exists pg_owner_profile_read on public.pg_owner_profiles;
create policy pg_owner_profile_read on public.pg_owner_profiles for select to authenticated
 using(user_id=(select auth.uid()) or (select public.pg_is_moderator()));
drop policy if exists pg_owner_submission_read on public.pg_owner_submissions;
create policy pg_owner_submission_read on public.pg_owner_submissions for select to authenticated
 using(user_id=(select auth.uid()) or (select public.pg_is_moderator()));
drop policy if exists pg_owner_listing_public on public.pg_owner_listings;
create policy pg_owner_listing_public on public.pg_owner_listings for select to anon,authenticated using(true);

-- The public JSON contains only whitelisted property/offer attributes (no contact or evidence fields).
create or replace function public.pg_owner_data_valid(p_data jsonb) returns boolean
language plpgsql immutable set search_path='' as $$
declare k text; v jsonb; city text;
begin
 if p_data is null or jsonb_typeof(p_data)<>'object' or octet_length(p_data::text)>4096 then return false; end if;
 if not (p_data ?& array['name','city','area','coords','rent','room_type','gender','amenities']) then return false; end if;
 city=p_data->>'city';
 if city is null or city not in ('Hyderabad','Bengaluru','Gurugram','Delhi','Pune') then return false; end if;
 for k,v in select key,value from jsonb_each(p_data) loop
  if k in ('name','area') then
   if jsonb_typeof(v)<>'string' or char_length(btrim(v#>>'{}')) not between 2 and 100 then return false; end if;
  elsif k='city' then
   if jsonb_typeof(v)<>'string' then return false; end if;
  elsif k='amenities' then
   if jsonb_typeof(v)<>'object' then return false; end if;
  elsif k in ('coords','rent','deposit','room_type','gender','availability') then
   if not public.pg_fact_valid(k,v,city) then return false; end if;
  else return false;
  end if;
 end loop;
 for k,v in select key,value from jsonb_each(p_data->'amenities') loop
  if k not in ('wifi','ac','food','laundry','gym','attached_bath','power_backup','housekeeping','parking','flexible_curfew','workspace','kitchen') or not public.pg_fact_valid(k,v,city) then return false; end if;
 end loop;
 return true;
exception when others then return false;
end $$;
revoke all on function public.pg_owner_data_valid(jsonb) from public,anon,authenticated;

create or replace function public.pg_register_owner(p_business_name text,p_attested boolean) returns boolean
language plpgsql security definer set search_path='' as $$
declare uid uuid:=auth.uid();
begin
 if uid is null then raise exception using errcode='42501',message='Sign in required'; end if;
 if p_attested is distinct from true or p_business_name is null or char_length(btrim(p_business_name)) not between 2 and 100 then
  raise exception using errcode='22023',message='Invalid business name or missing attestation';
 end if;
 insert into public.pg_owner_profiles(user_id,business_name) values(uid,btrim(p_business_name))
 on conflict(user_id) do update set business_name=excluded.business_name;
 return true;
end $$;

create or replace function public.pg_submit_owner_listing(p_data jsonb,p_observed_on date,p_evidence_note text,p_publish_consent boolean) returns uuid
language plpgsql security definer set search_path='' as $$
declare uid uuid:=auth.uid(); rid uuid; today date:=(now() at time zone 'Asia/Kolkata')::date;
begin
 if uid is null or not exists(select 1 from public.pg_owner_profiles where user_id=uid) then raise exception using errcode='42501',message='Owner registration required'; end if;
 if p_publish_consent is distinct from true or not public.pg_owner_data_valid(p_data) or p_observed_on is null or p_observed_on not between today-30 and today
    or p_evidence_note is null or char_length(btrim(p_evidence_note)) not between 10 and 1000 then
  raise exception using errcode='22023',message='Invalid offer, observation date, evidence or consent';
 end if;
 perform pg_advisory_xact_lock(hashtextextended(uid::text,31));
 if (select count(*) from public.pg_owner_submissions where user_id=uid and status='pending')>=5 or
    (select count(*) from public.pg_owner_submissions where user_id=uid and created_at>now()-interval '24 hours')>=10 then
  raise exception using errcode='22023',message='Submission limit reached'; end if;
 insert into public.pg_owner_submissions(user_id,data,observed_on,evidence_note) values(uid,p_data,p_observed_on,btrim(p_evidence_note)) returning id into rid;
 return rid;
end $$;

create or replace function public.pg_review_owner_listing(p_id uuid,p_decision text,p_note text) returns text
language plpgsql security definer set search_path='' as $$
declare item public.pg_owner_submissions%rowtype; lid text:='owner-'||p_id::text; next_status text;
begin
 if not public.pg_is_moderator() then raise exception using errcode='42501',message='Moderator required'; end if;
 if p_decision is null or p_decision not in ('approve','reject','revoke') or p_note is null or char_length(btrim(p_note)) not between 5 and 500 then
  raise exception using errcode='22023',message='Invalid review'; end if;
 select * into item from public.pg_owner_submissions where id=p_id for update;
 if not found then raise exception using errcode='22023',message='Unknown submission'; end if;
 if p_decision='approve' then
  if item.user_id=auth.uid() then raise exception using errcode='42501',message='Cannot self-approve'; end if;
  if item.status<>'pending' or item.user_id is null or item.observed_on < (now() at time zone 'Asia/Kolkata')::date-30 then raise exception using errcode='22023',message='Only fresh pending submissions can be approved'; end if;
  insert into public.pg_listing_catalog(listing_id,city) values(lid,item.data->>'city');
  insert into public.pg_owner_listings(listing_id,data,observed_on) values(lid,item.data,item.observed_on);
  next_status='approved';
 elsif p_decision='reject' and item.status='pending' then next_status='rejected';
 elsif p_decision='revoke' and item.status='approved' then
  delete from public.pg_owner_listings where listing_id=lid;
  next_status='revoked';
 else raise exception using errcode='22023',message='Invalid status transition';
 end if;
 update public.pg_owner_submissions set status=next_status,reviewed_by=auth.uid(),reviewed_at=now(),review_note=btrim(p_note) where id=p_id;
 return next_status;
end $$;

create or replace function public.pg_withdraw_owner_listing(p_id uuid) returns text
language plpgsql security definer set search_path='' as $$
declare item public.pg_owner_submissions%rowtype;
begin
 if auth.uid() is null then raise exception using errcode='42501',message='Sign in required'; end if;
 select * into item from public.pg_owner_submissions where id=p_id and user_id=auth.uid() for update;
 if not found then raise exception using errcode='42501',message='Submission unavailable'; end if;
 if item.status not in ('pending','approved') then raise exception using errcode='22023',message='Submission is not active'; end if;
 delete from public.pg_owner_listings where listing_id='owner-'||p_id::text;
 update public.pg_owner_submissions set status='withdrawn' where id=p_id;
 return 'withdrawn';
end $$;

revoke all on function public.pg_register_owner(text,boolean),public.pg_submit_owner_listing(jsonb,date,text,boolean),public.pg_review_owner_listing(uuid,text,text),public.pg_withdraw_owner_listing(uuid) from public,anon;
grant execute on function public.pg_register_owner(text,boolean),public.pg_submit_owner_listing(jsonb,date,text,boolean),public.pg_review_owner_listing(uuid,text,text),public.pg_withdraw_owner_listing(uuid) to authenticated;
commit;
