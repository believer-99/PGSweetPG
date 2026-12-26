-- Apply after 003. Private, opt-in, per-city/dataset adaptive preference learning.
begin;
create table if not exists public.pg_learning_settings (
 user_id uuid primary key references auth.users(id) on delete cascade,
 enabled boolean not null default false,
 updated_at timestamptz not null default now()
);
create table if not exists public.pg_learning_models (
 user_id uuid not null references auth.users(id) on delete cascade,
 city text not null check(city in ('Hyderabad','Bengaluru','Gurugram','Delhi','Pune')),
 mode text not null check(mode in ('demo','live')),
 weights jsonb not null,
 revision integer not null default 1 check(revision>0),
 updated_at timestamptz not null default now(),
 primary key(user_id,city,mode)
);
create table if not exists public.pg_learning_events (
 user_id uuid not null references auth.users(id) on delete cascade,
 event_id uuid not null,
 city text not null,
 mode text not null,
 chosen_id text not null check(char_length(chosen_id) between 1 and 128),
 rejected_id text not null check(char_length(rejected_id) between 1 and 128 and rejected_id<>chosen_id),
 delta jsonb not null,
 static_correct boolean,
 personalized_correct boolean,
 created_at timestamptz not null default now(),
 primary key(user_id,event_id),
 foreign key(user_id,city,mode) references public.pg_learning_models(user_id,city,mode) on delete cascade
);
alter table public.pg_learning_settings enable row level security;
alter table public.pg_learning_models enable row level security;
alter table public.pg_learning_events enable row level security;
revoke all on public.pg_learning_settings,public.pg_learning_models,public.pg_learning_events from public,anon,authenticated;
grant select on public.pg_learning_settings,public.pg_learning_models,public.pg_learning_events to authenticated;
drop policy if exists pg_learning_settings_read on public.pg_learning_settings;
create policy pg_learning_settings_read on public.pg_learning_settings for select to authenticated using(user_id=(select auth.uid()));
drop policy if exists pg_learning_models_read on public.pg_learning_models;
create policy pg_learning_models_read on public.pg_learning_models for select to authenticated using(user_id=(select auth.uid()));
drop policy if exists pg_learning_events_read on public.pg_learning_events;
create policy pg_learning_events_read on public.pg_learning_events for select to authenticated using(user_id=(select auth.uid()));

create or replace function public.pg_learning_available() returns boolean language sql stable set search_path='' as $$ select true; $$;
revoke all on function public.pg_learning_available() from public;
grant execute on function public.pg_learning_available() to anon,authenticated;

create or replace function public.pg_set_learning_consent(p_enabled boolean) returns boolean
language plpgsql security definer set search_path='' as $$
declare uid uuid:=auth.uid();
begin
 if uid is null then raise exception using errcode='42501',message='Sign in required'; end if;
 if p_enabled is null then raise exception using errcode='22023',message='Invalid consent'; end if;
 perform pg_advisory_xact_lock(hashtextextended(uid::text,41));
 insert into public.pg_learning_settings(user_id,enabled) values(uid,p_enabled) on conflict(user_id) do update set enabled=excluded.enabled,updated_at=now();
 -- Revoking consent deletes every stored model and its feedback events atomically.
 if not p_enabled then delete from public.pg_learning_models where user_id=uid; end if;
 return p_enabled;
end $$;

create or replace function public.pg_reset_learning() returns boolean
language plpgsql security definer set search_path='' as $$
declare uid uuid:=auth.uid();
begin
 if uid is null then raise exception using errcode='42501',message='Sign in required'; end if;
 perform pg_advisory_xact_lock(hashtextextended(uid::text,41));
 delete from public.pg_learning_models where user_id=uid;
 return true;
end $$;

create or replace function public.pg_save_learning_event(p_event_id uuid,p_city text,p_mode text,p_chosen text,p_rejected text,p_delta jsonb,p_weights jsonb,p_revision integer,p_static_correct boolean,p_personalized_correct boolean) returns integer
language plpgsql security definer set search_path='' as $$
declare uid uuid:=auth.uid(); k text; v jsonb; total numeric:=0; rev integer;
begin
 if uid is null then raise exception using errcode='42501',message='Sign in required'; end if;
 perform pg_advisory_xact_lock(hashtextextended(uid::text,41));
 if not exists(select 1 from public.pg_learning_settings where user_id=uid and enabled) then raise exception using errcode='42501',message='Learning consent required'; end if;
 if p_event_id is null or p_city is null or p_city not in ('Hyderabad','Bengaluru','Gurugram','Delhi','Pune') or p_mode is null or p_mode not in ('demo','live')
 or p_chosen is null or p_rejected is null or p_chosen=p_rejected or char_length(p_chosen) not between 1 and 128 or char_length(p_rejected) not between 1 and 128
 or p_revision is null or p_revision<0 or p_weights is null or jsonb_typeof(p_weights)<>'object' or p_delta is null or jsonb_typeof(p_delta)<>'object'
 or not(p_weights ?& array['rent','distance','amenities','lifestyle','confidence']) then raise exception using errcode='22023',message='Invalid learning event'; end if;
 for k,v in select key,value from jsonb_each(p_weights) loop
  if k not in ('rent','distance','amenities','lifestyle','confidence') or jsonb_typeof(v)<>'number' or (v::text)::numeric not between 0 and 100 then raise exception using errcode='22023',message='Invalid weight'; end if;
  total=total+(v::text)::numeric;
 end loop;
 if abs(total-100)>.1 or not (p_delta ?& array['rent','confidence']) then raise exception using errcode='22023',message='Invalid model'; end if;
 for k,v in select key,value from jsonb_each(p_delta) loop
  if k not in ('rent','distance','amenities','lifestyle','confidence') or jsonb_typeof(v)<>'number' or abs((v::text)::numeric)>1.000001 then raise exception using errcode='22023',message='Invalid feature delta'; end if;
 end loop;
 select revision into rev from public.pg_learning_models where user_id=uid and city=p_city and mode=p_mode;
 rev=coalesce(rev,0);
 if exists(select 1 from public.pg_learning_events where user_id=uid and event_id=p_event_id) then return rev; end if;
 if rev<>p_revision then raise exception using errcode='22023',message='Model updated, retry'; end if;
 if (select count(*) from public.pg_learning_events where user_id=uid)>=1000 or (select count(*) from public.pg_learning_events where user_id=uid and created_at>now()-interval '24 hours')>=100 then
  raise exception using errcode='22023',message='Learning history limit reached'; end if;
 insert into public.pg_learning_models(user_id,city,mode,weights,revision) values(uid,p_city,p_mode,p_weights,rev+1)
 on conflict(user_id,city,mode) do update set weights=excluded.weights,revision=excluded.revision,updated_at=now();
 insert into public.pg_learning_events(user_id,event_id,city,mode,chosen_id,rejected_id,delta,static_correct,personalized_correct)
 values(uid,p_event_id,p_city,p_mode,p_chosen,p_rejected,p_delta,p_static_correct,p_personalized_correct);
 return rev+1;
end $$;

revoke all on function public.pg_set_learning_consent(boolean),public.pg_reset_learning(),public.pg_save_learning_event(uuid,text,text,text,text,jsonb,jsonb,integer,boolean,boolean) from public,anon;
grant execute on function public.pg_set_learning_consent(boolean),public.pg_reset_learning(),public.pg_save_learning_event(uuid,text,text,text,text,jsonb,jsonb,integer,boolean,boolean) to authenticated;
commit;
