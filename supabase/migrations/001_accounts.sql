-- Run once in the PGSweetPG Supabase project's SQL Editor. No service-role key needed.
begin;
create table if not exists public.pg_profiles (
  user_id uuid primary key references auth.users(id) on delete cascade,
  display_name text not null default '' check (char_length(display_name)<=80),
  preferences jsonb not null default '{}' check (jsonb_typeof(preferences)='object' and octet_length(preferences::text)<=12000),
  mode text not null default 'demo' check(mode in ('demo','live')),
  remember_history boolean not null default false,
  updated_at timestamptz not null default now()
);
create table if not exists public.pg_search_history (
  id uuid primary key default gen_random_uuid(),
  user_id uuid not null references auth.users(id) on delete cascade,
  query text not null check(char_length(query) between 1 and 1500),
  preferences jsonb not null check(jsonb_typeof(preferences)='object' and octet_length(preferences::text)<=12000),
  mode text not null check(mode in ('demo','live')),
  source text not null check(source in ('search','assistant')),
  view_limit integer check(view_limit between 1 and 50),
  result_ids text[] not null check(cardinality(result_ids)<=100),
  result_count integer not null check(result_count>=0),
  created_at timestamptz not null default now()
);
create index if not exists pg_history_user_created on public.pg_search_history(user_id,created_at desc);
create table if not exists public.pg_shortlist (
  user_id uuid not null references auth.users(id) on delete cascade,
  listing_id text not null check(char_length(listing_id) between 1 and 128),
  mode text not null check(mode in ('demo','live')),
  created_at timestamptz not null default now(),
  primary key(user_id,listing_id)
);
alter table public.pg_profiles enable row level security;
alter table public.pg_search_history enable row level security;
alter table public.pg_shortlist enable row level security;
revoke all on public.pg_profiles,public.pg_search_history,public.pg_shortlist from anon,authenticated;
grant select,insert,update on public.pg_profiles to authenticated;
grant select,insert,delete on public.pg_search_history to authenticated;
grant select,insert,delete on public.pg_shortlist to authenticated;
drop policy if exists pg_profile_read on public.pg_profiles;
create policy pg_profile_read on public.pg_profiles for select to authenticated using ((select auth.uid())=user_id);
drop policy if exists pg_profile_insert on public.pg_profiles;
create policy pg_profile_insert on public.pg_profiles for insert to authenticated with check ((select auth.uid())=user_id);
drop policy if exists pg_profile_update on public.pg_profiles;
create policy pg_profile_update on public.pg_profiles for update to authenticated using ((select auth.uid())=user_id) with check ((select auth.uid())=user_id);
drop policy if exists pg_history_read on public.pg_search_history;
create policy pg_history_read on public.pg_search_history for select to authenticated using ((select auth.uid())=user_id);
drop policy if exists pg_history_insert on public.pg_search_history;
create policy pg_history_insert on public.pg_search_history for insert to authenticated with check ((select auth.uid())=user_id);
drop policy if exists pg_history_delete on public.pg_search_history;
create policy pg_history_delete on public.pg_search_history for delete to authenticated using ((select auth.uid())=user_id);
drop policy if exists pg_shortlist_read on public.pg_shortlist;
create policy pg_shortlist_read on public.pg_shortlist for select to authenticated using ((select auth.uid())=user_id);
drop policy if exists pg_shortlist_insert on public.pg_shortlist;
create policy pg_shortlist_insert on public.pg_shortlist for insert to authenticated with check ((select auth.uid())=user_id);
drop policy if exists pg_shortlist_delete on public.pg_shortlist;
create policy pg_shortlist_delete on public.pg_shortlist for delete to authenticated using ((select auth.uid())=user_id);
commit;
