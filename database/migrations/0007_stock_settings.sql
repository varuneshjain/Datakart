-- Stock planning settings for each business.
--
-- The data does not say how long suppliers take, so the business gives it here: lead time,
-- how much it varies, the service level (how rarely it accepts running out) and when stock
-- counts as too much. A business with no row uses the defaults in app/ml/inventory.py
-- (14 ± 4 days, 95%, 90 days).
--
-- Every member can read the settings, because the Stock and Advice pages use them.
-- Only owners and admins can save them, and only in their own name.

create table app.stock_settings (
    organization_id uuid primary key references app.organizations (id) on delete cascade,
    lead_time_days numeric(4, 1) not null check (lead_time_days between 1 and 180),
    lead_time_sd_days numeric(4, 1) not null check (lead_time_sd_days between 0 and 60),
    service_level numeric(3, 1) not null check (service_level between 80 and 99.9),
    overstock_days integer not null check (overstock_days between 30 and 365),
    updated_by uuid not null default app.current_user_id(),
    updated_at timestamptz not null default now()
);

alter table app.stock_settings enable row level security;

create policy "Members can read"
    on app.stock_settings for select to app_api
    using (organization_id = any ((select app.member_organization_ids())::uuid[]));

create policy "Owners and admins can save"
    on app.stock_settings for insert to app_api
    with check (
        app.has_role(organization_id, array['owner', 'admin'])
        and updated_by = app.current_user_id()
    );

create policy "Owners and admins can change"
    on app.stock_settings for update to app_api
    using (app.has_role(organization_id, array['owner', 'admin']))
    with check (
        app.has_role(organization_id, array['owner', 'admin'])
        and updated_by = app.current_user_id()
    );

grant select, insert, update on app.stock_settings to app_api;
