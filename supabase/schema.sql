create table if not exists public.user_profiles (
    user_id uuid primary key references auth.users (id) on delete cascade,
    data jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

alter table public.user_profiles enable row level security;

revoke all on table public.user_profiles from anon, authenticated;
grant select, insert, update on table public.user_profiles to authenticated;

drop policy if exists "Users read their own profile" on public.user_profiles;
create policy "Users read their own profile"
    on public.user_profiles for select to authenticated
    using ((select auth.uid()) = user_id);

drop policy if exists "Users create their own profile" on public.user_profiles;
create policy "Users create their own profile"
    on public.user_profiles for insert to authenticated
    with check ((select auth.uid()) = user_id);

drop policy if exists "Users update their own profile" on public.user_profiles;
create policy "Users update their own profile"
    on public.user_profiles for update to authenticated
    using ((select auth.uid()) = user_id)
    with check ((select auth.uid()) = user_id);
