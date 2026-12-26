-- Decisions about recommendations.
--
-- Recommendations are worked out from the data on every request and are not stored.
-- Only what people decided about them is stored here. Nothing is ever carried out
-- automatically: accepting a recommendation only records that someone agreed with it.
--
-- The history is append-only: rows are never changed or deleted, so it always shows
-- who decided what and when. The latest row for a recommendation is its current state.

create table app.recommendation_decisions (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null references app.organizations (id) on delete cascade,
    -- Kind and subject, for example 'restock:MM-KID-001'. The same advice for the same
    -- product or group gets the same key on every request.
    recommendation_key text not null check (char_length(recommendation_key) between 3 and 200),
    kind text not null check (kind in (
        'produce_more', 'produce_less', 'restock', 'price_review',
        'category_demand', 'retention', 'poor_profitability'
    )),
    title text not null check (char_length(title) between 1 and 300),
    decision text not null check (decision in ('accepted', 'dismissed', 'reopened')),
    note text check (note is null or char_length(note) <= 1000),
    decided_by uuid not null default app.current_user_id(),
    decided_at timestamptz not null default now()
);

create index recommendation_decisions_latest
    on app.recommendation_decisions (organization_id, recommendation_key, decided_at desc);

alter table app.recommendation_decisions enable row level security;

create policy "Members can read"
    on app.recommendation_decisions for select to app_api
    using (organization_id = any ((select app.member_organization_ids())::uuid[]));

-- Owners, admins and analysts can record a decision, only in their own name.
create policy "Members who analyse can decide"
    on app.recommendation_decisions for insert to app_api
    with check (
        app.has_role(organization_id, array['owner', 'admin', 'analyst'])
        and decided_by = app.current_user_id()
    );

grant select, insert on app.recommendation_decisions to app_api;
