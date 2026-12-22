-- Customers, orders, returns, stock, money, and file imports.
-- Never edit this file after it has been applied.

-- GST on clothing depends on the price of each piece and on the date.
-- These rates are the same for every organization.

create table app.tax_rates (
    id serial primary key,
    product_group text not null check (product_group in ('apparel')),
    -- The rate applies to pieces priced up to this amount. Empty means no limit.
    max_unit_price numeric(14, 2) check (max_unit_price > 0),
    rate_percent numeric(5, 2) not null check (rate_percent between 0 and 100),
    effective_from date not null,
    effective_to date,
    check (effective_to is null or effective_to > effective_from)
);

insert into app.tax_rates
    (product_group, max_unit_price, rate_percent, effective_from, effective_to)
values
    ('apparel', 1000, 5, '2017-07-01', '2025-09-22'),
    ('apparel', null, 12, '2017-07-01', '2025-09-22'),
    ('apparel', 2500, 5, '2025-09-22', null),
    ('apparel', null, 18, '2025-09-22', null);

-- One row per uploaded file or generated dataset.

create table app.import_batches (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null references app.organizations (id) on delete cascade,
    source text not null check (source in ('synthetic', 'csv_import', 'api')),
    file_name text check (char_length(file_name) <= 255),
    status text not null default 'processing'
        check (status in ('processing', 'completed', 'failed')),
    rows_read integer not null default 0 check (rows_read >= 0),
    rows_saved integer not null default 0 check (rows_saved >= 0),
    created_by uuid references app.profiles (id) on delete set null,
    created_at timestamptz not null default now(),
    completed_at timestamptz,
    unique (organization_id, id)
);

create table app.import_errors (
    id bigint generated always as identity primary key,
    organization_id uuid not null,
    import_batch_id uuid not null,
    row_number integer not null check (row_number > 0),
    column_name text,
    message text not null,
    foreign key (organization_id, import_batch_id)
        references app.import_batches (organization_id, id) on delete cascade
);

create index import_errors_batch_idx on app.import_errors (organization_id, import_batch_id);

-- Customers. Names, emails, phone numbers and street addresses are never
-- stored. The same person on two marketplaces counts as two customers.

create table app.customers (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null references app.organizations (id) on delete cascade,
    marketplace_id text not null references app.marketplaces (id),
    external_customer_ref text not null check (char_length(btrim(external_customer_ref)) between 1 and 100),
    city text check (char_length(city) <= 80),
    state text check (char_length(state) <= 60),
    pincode text check (pincode ~ '^[1-9][0-9]{5}$'),
    data_source text not null check (data_source in ('synthetic', 'csv_import', 'api')),
    import_batch_id uuid,
    created_at timestamptz not null default now(),
    unique (organization_id, id),
    unique (organization_id, marketplace_id, external_customer_ref),
    foreign key (organization_id, import_batch_id)
        references app.import_batches (organization_id, id)
);

-- Orders. A purchase order is the platform buying stock from you,
-- so it never has a customer.

create table app.orders (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null references app.organizations (id) on delete cascade,
    marketplace_id text not null references app.marketplaces (id),
    external_order_id text not null check (char_length(btrim(external_order_id)) between 1 and 100),
    order_type text not null check (order_type in ('consumer', 'platform_po')),
    customer_id uuid,
    ordered_at timestamptz not null,
    ship_to_state text check (char_length(ship_to_state) <= 60),
    data_source text not null check (data_source in ('synthetic', 'csv_import', 'api')),
    import_batch_id uuid,
    created_at timestamptz not null default now(),
    unique (organization_id, id),
    unique (organization_id, marketplace_id, external_order_id),
    check (order_type = 'consumer' or customer_id is null),
    foreign key (organization_id, customer_id)
        references app.customers (organization_id, id),
    foreign key (organization_id, import_batch_id)
        references app.import_batches (organization_id, id)
);

create index orders_ordered_at_idx on app.orders (organization_id, ordered_at);
create index orders_marketplace_idx on app.orders (organization_id, marketplace_id, ordered_at);
create index orders_customer_idx on app.orders (organization_id, customer_id);

create table app.order_items (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null,
    order_id uuid not null,
    variant_id uuid not null,
    quantity integer not null check (quantity > 0),
    mrp numeric(14, 2) not null check (mrp > 0),
    -- Price per piece after your discount, with GST included.
    unit_selling_price numeric(14, 2) not null check (unit_selling_price >= 0),
    gst_rate_percent numeric(5, 2) not null check (gst_rate_percent between 0 and 100),
    -- rto: sent but never delivered, so it came back to you.
    status text not null
        check (status in ('placed', 'shipped', 'delivered', 'returned', 'cancelled', 'rto')),
    shipped_at timestamptz,
    delivered_at timestamptz,
    unique (organization_id, id),
    check (unit_selling_price <= mrp),
    check (delivered_at is null or (shipped_at is not null and delivered_at >= shipped_at)),
    foreign key (organization_id, order_id)
        references app.orders (organization_id, id) on delete cascade,
    foreign key (organization_id, variant_id)
        references app.product_variants (organization_id, id)
);

create index order_items_order_idx on app.order_items (organization_id, order_id);
create index order_items_variant_idx on app.order_items (organization_id, variant_id);

create table app.returns (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null,
    order_item_id uuid not null,
    quantity integer not null check (quantity > 0),
    returned_at timestamptz not null,
    reason text check (char_length(reason) <= 200),
    -- resellable: back in stock. damaged: written off.
    condition text not null check (condition in ('resellable', 'damaged')),
    refund_amount numeric(14, 2) not null check (refund_amount >= 0),
    data_source text not null check (data_source in ('synthetic', 'csv_import', 'api')),
    import_batch_id uuid,
    unique (organization_id, id),
    foreign key (organization_id, order_item_id)
        references app.order_items (organization_id, id) on delete cascade,
    foreign key (organization_id, import_batch_id)
        references app.import_batches (organization_id, id)
);

create index returns_item_idx on app.returns (organization_id, order_item_id);

-- Stock you have now, by place, such as your warehouse or a marketplace's.

create table app.inventory (
    organization_id uuid not null,
    variant_id uuid not null,
    location text not null check (location ~ '^[a-z0-9_]{1,40}$'),
    on_hand integer not null check (on_hand >= 0),
    updated_at timestamptz not null default now(),
    primary key (organization_id, variant_id, location),
    foreign key (organization_id, variant_id)
        references app.product_variants (organization_id, id) on delete cascade
);

-- Stock at the end of each day. Needed to work out stock turnover.

create table app.inventory_snapshots (
    organization_id uuid not null,
    variant_id uuid not null,
    location text not null check (location ~ '^[a-z0-9_]{1,40}$'),
    snapshot_date date not null,
    on_hand integer not null check (on_hand >= 0),
    primary key (organization_id, variant_id, snapshot_date, location),
    foreign key (organization_id, variant_id)
        references app.product_variants (organization_id, id) on delete cascade
);

create index inventory_snapshots_date_idx
    on app.inventory_snapshots (organization_id, snapshot_date);

-- Money a marketplace paid you for a period.

create table app.settlements (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null references app.organizations (id) on delete cascade,
    marketplace_id text not null references app.marketplaces (id),
    external_ref text not null check (char_length(btrim(external_ref)) between 1 and 100),
    period_start date not null,
    period_end date not null,
    gross_amount numeric(14, 2) not null,
    fees numeric(14, 2) not null default 0 check (fees >= 0),
    -- TCS and TDS held back by the marketplace.
    tax_withheld numeric(14, 2) not null default 0 check (tax_withheld >= 0),
    net_paid numeric(14, 2) not null,
    paid_on date,
    data_source text not null check (data_source in ('synthetic', 'csv_import', 'api')),
    import_batch_id uuid,
    unique (organization_id, marketplace_id, external_ref),
    check (period_end >= period_start),
    foreign key (organization_id, import_batch_id)
        references app.import_batches (organization_id, id)
);

-- Costs other than the product itself. Each can belong to one order item,
-- one order, or the whole business.

create table app.expenses (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null references app.organizations (id) on delete cascade,
    expense_type text not null check (expense_type in (
        'commission', 'shipping', 'return_shipping', 'platform_fee',
        'advertising', 'return_writeoff', 'other'
    )),
    amount numeric(14, 2) not null check (amount >= 0),
    incurred_on date not null,
    marketplace_id text references app.marketplaces (id),
    order_id uuid,
    order_item_id uuid,
    description text check (char_length(description) <= 200),
    data_source text not null check (data_source in ('synthetic', 'csv_import', 'api')),
    import_batch_id uuid,
    check (order_id is null or order_item_id is null),
    foreign key (organization_id, order_id)
        references app.orders (organization_id, id) on delete cascade,
    foreign key (organization_id, order_item_id)
        references app.order_items (organization_id, id) on delete cascade,
    foreign key (organization_id, import_batch_id)
        references app.import_batches (organization_id, id)
);

create index expenses_date_idx on app.expenses (organization_id, incurred_on);
create index expenses_order_idx on app.expenses (organization_id, order_id);
create index expenses_item_idx on app.expenses (organization_id, order_item_id);

create trigger inventory_set_updated_at
    before update on app.inventory
    for each row execute function app.set_updated_at();

-- Row-level security

alter table app.tax_rates enable row level security;

create policy "Anyone signed in can see tax rates"
    on app.tax_rates for select to app_api
    using (true);

grant select on app.tax_rates to app_api;

-- Every member can read. Only owners and admins can change data.
do $$
declare
    table_name text;
begin
    foreach table_name in array array[
        'import_batches', 'import_errors', 'customers', 'orders', 'order_items',
        'returns', 'inventory', 'inventory_snapshots', 'settlements', 'expenses'
    ]
    loop
        execute format('alter table app.%I enable row level security', table_name);

        execute format(
            'create policy "Members can read" on app.%I for select to app_api '
            'using (app.is_member(organization_id))',
            table_name
        );
        execute format(
            'create policy "Owners and admins can add" on app.%I for insert to app_api '
            'with check (app.has_role(organization_id, array[''owner'', ''admin'']))',
            table_name
        );
        execute format(
            'create policy "Owners and admins can change" on app.%I for update to app_api '
            'using (app.has_role(organization_id, array[''owner'', ''admin''])) '
            'with check (app.has_role(organization_id, array[''owner'', ''admin'']))',
            table_name
        );
        execute format(
            'create policy "Owners and admins can delete" on app.%I for delete to app_api '
            'using (app.has_role(organization_id, array[''owner'', ''admin'']))',
            table_name
        );

        execute format(
            'grant select, insert, update, delete on app.%I to app_api', table_name
        );
    end loop;
end
$$;
