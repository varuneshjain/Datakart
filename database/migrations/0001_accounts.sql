-- Users, organizations, and the rules that keep each organization's
-- data separate. Never edit this file after it has been applied.

create schema app;

-- The backend will use this role. It owns no tables and must obey
-- every row-level security policy below.
do $$
begin
    if not exists (select from pg_roles where rolname = 'app_api') then
        create role app_api nologin;
    end if;
end
$$;
grant app_api to current_user;
grant usage on schema app to app_api;

-- Tables

create table app.organizations (
    id uuid primary key default gen_random_uuid(),
    name text not null check (char_length(btrim(name)) between 2 and 100),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table app.profiles (
    id uuid primary key references auth.users (id) on delete cascade,
    full_name text not null check (char_length(btrim(full_name)) between 1 and 100),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table app.organization_members (
    organization_id uuid not null references app.organizations (id) on delete cascade,
    user_id uuid not null references app.profiles (id) on delete cascade,
    role text not null check (role in ('owner', 'admin', 'analyst', 'viewer')),
    created_at timestamptz not null default now(),
    primary key (organization_id, user_id)
);

create index organization_members_user_id_idx
    on app.organization_members (user_id);

-- Keep updated_at correct

create function app.set_updated_at() returns trigger
language plpgsql
set search_path = ''
as $$
begin
    new.updated_at = now();
    return new;
end
$$;

create trigger organizations_set_updated_at
    before update on app.organizations
    for each row execute function app.set_updated_at();

create trigger profiles_set_updated_at
    before update on app.profiles
    for each row execute function app.set_updated_at();

-- Who is asking? The backend sets app.user_id for each request.

create function app.current_user_id() returns uuid
language sql stable
set search_path = ''
as $$
    select nullif(current_setting('app.user_id', true), '')::uuid
$$;

create function app.has_role(target_organization uuid, allowed_roles text[])
returns boolean
language sql stable security definer
set search_path = ''
as $$
    select exists (
        select 1
        from app.organization_members
        where organization_id = target_organization
          and user_id = app.current_user_id()
          and role = any (allowed_roles)
    )
$$;

create function app.is_member(target_organization uuid) returns boolean
language sql stable
set search_path = ''
as $$
    select app.has_role(
        target_organization,
        array['owner', 'admin', 'analyst', 'viewer']
    )
$$;

create function app.shares_organization(other_user uuid) returns boolean
language sql stable security definer
set search_path = ''
as $$
    select exists (
        select 1
        from app.organization_members as mine
        join app.organization_members as theirs
          on theirs.organization_id = mine.organization_id
        where mine.user_id = app.current_user_id()
          and theirs.user_id = other_user
    )
$$;

-- The only way to create an organization. The creator becomes its owner.

create function app.create_organization(organization_name text) returns uuid
language plpgsql security definer
set search_path = ''
as $$
declare
    new_id uuid;
begin
    if app.current_user_id() is null then
        raise exception 'A signed-in user is required'
            using errcode = 'insufficient_privilege';
    end if;

    insert into app.organizations (name)
    values (btrim(organization_name))
    returning id into new_id;

    insert into app.organization_members (organization_id, user_id, role)
    values (new_id, app.current_user_id(), 'owner');

    return new_id;
end
$$;

-- Row-level security

alter table app.organizations enable row level security;
alter table app.profiles enable row level security;
alter table app.organization_members enable row level security;

create policy "Members can see their organization"
    on app.organizations for select to app_api
    using (app.is_member(id));

create policy "Owners and admins can rename their organization"
    on app.organizations for update to app_api
    using (app.has_role(id, array['owner', 'admin']))
    with check (app.has_role(id, array['owner', 'admin']));

create policy "Users can see themselves and their colleagues"
    on app.profiles for select to app_api
    using (id = app.current_user_id() or app.shares_organization(id));

create policy "Users can create their own profile"
    on app.profiles for insert to app_api
    with check (id = app.current_user_id());

create policy "Users can change their own profile"
    on app.profiles for update to app_api
    using (id = app.current_user_id())
    with check (id = app.current_user_id());

create policy "Members can see who is in their organization"
    on app.organization_members for select to app_api
    using (app.is_member(organization_id));

-- Permissions: only what the backend needs

grant select, update (name) on app.organizations to app_api;
grant select, insert (id, full_name), update (full_name) on app.profiles to app_api;
grant select on app.organization_members to app_api;

revoke execute on all functions in schema app from public;
grant execute on function
    app.current_user_id(),
    app.has_role(uuid, text[]),
    app.is_member(uuid),
    app.shares_organization(uuid),
    app.create_organization(text)
to app_api;
