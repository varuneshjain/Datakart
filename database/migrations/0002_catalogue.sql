-- Marketplaces and the product catalogue.
-- Never edit this file after it has been applied.

-- Marketplaces are the same for every organization.

create table app.marketplaces (
    id text primary key check (id ~ '^[a-z_]+$'),
    name text not null unique,
    sort_order smallint not null
);

insert into app.marketplaces (id, name, sort_order) values
    ('amazon', 'Amazon', 1),
    ('flipkart', 'Flipkart', 2),
    ('meesho', 'Meesho', 3),
    ('myntra', 'Myntra', 4),
    ('blinkit', 'Blinkit', 5),
    ('zepto', 'Zepto', 6);

-- Each table below belongs to one organization. "unique (organization_id, id)"
-- lets other tables point to a row only within the same organization.

create table app.marketplace_connections (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null references app.organizations (id) on delete cascade,
    marketplace_id text not null references app.marketplaces (id),
    -- marketplace: customers buy from you on the platform.
    -- purchase_order: the platform buys stock from you (common on Blinkit and Zepto).
    business_model text not null check (business_model in ('marketplace', 'purchase_order')),
    -- There is no live API connection yet, so "api" is only for the future.
    status text not null default 'not_connected'
        check (status in ('not_connected', 'csv_import', 'api')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (organization_id, marketplace_id)
);

create table app.categories (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null references app.organizations (id) on delete cascade,
    name text not null check (char_length(btrim(name)) between 1 and 80),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (organization_id, id)
);

create unique index categories_name_idx
    on app.categories (organization_id, lower(btrim(name)));

create table app.products (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null references app.organizations (id) on delete cascade,
    category_id uuid not null,
    style_code text not null check (char_length(btrim(style_code)) between 1 and 60),
    name text not null check (char_length(btrim(name)) between 1 and 200),
    gender text check (gender in ('men', 'women', 'unisex', 'boys', 'girls')),
    is_active boolean not null default true,
    data_source text not null check (data_source in ('synthetic', 'csv_import', 'api')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (organization_id, id),
    unique (organization_id, style_code),
    foreign key (organization_id, category_id)
        references app.categories (organization_id, id)
);

create index products_category_idx on app.products (organization_id, category_id);

-- One row per size and colour of a product, such as "Blue, M".
create table app.product_variants (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null references app.organizations (id) on delete cascade,
    product_id uuid not null,
    sku text not null check (char_length(btrim(sku)) between 1 and 80),
    size text not null check (char_length(btrim(size)) between 1 and 20),
    colour text not null check (char_length(btrim(colour)) between 1 and 40),
    mrp numeric(14, 2) not null check (mrp > 0),
    is_active boolean not null default true,
    data_source text not null check (data_source in ('synthetic', 'csv_import', 'api')),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (organization_id, id),
    unique (organization_id, sku),
    unique (organization_id, product_id, size, colour),
    foreign key (organization_id, product_id)
        references app.products (organization_id, id) on delete cascade
);

-- What one unit costs you. A new row starts a new cost from that date,
-- so profit on older sales does not change.
create table app.variant_costs (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null references app.organizations (id) on delete cascade,
    variant_id uuid not null,
    unit_cost numeric(14, 2) not null check (unit_cost >= 0),
    effective_from date not null,
    created_at timestamptz not null default now(),
    unique (organization_id, variant_id, effective_from),
    foreign key (organization_id, variant_id)
        references app.product_variants (organization_id, id) on delete cascade
);

-- The code a marketplace uses for one of your variants, such as an ASIN.
create table app.marketplace_sku_mappings (
    id uuid primary key default gen_random_uuid(),
    organization_id uuid not null references app.organizations (id) on delete cascade,
    variant_id uuid not null,
    marketplace_id text not null references app.marketplaces (id),
    external_sku text not null check (char_length(btrim(external_sku)) between 1 and 80),
    created_at timestamptz not null default now(),
    unique (organization_id, marketplace_id, external_sku),
    unique (organization_id, marketplace_id, variant_id),
    foreign key (organization_id, variant_id)
        references app.product_variants (organization_id, id) on delete cascade
);

create index marketplace_sku_mappings_variant_idx
    on app.marketplace_sku_mappings (organization_id, variant_id);

-- Keep updated_at correct

create trigger marketplace_connections_set_updated_at
    before update on app.marketplace_connections
    for each row execute function app.set_updated_at();
create trigger categories_set_updated_at
    before update on app.categories
    for each row execute function app.set_updated_at();
create trigger products_set_updated_at
    before update on app.products
    for each row execute function app.set_updated_at();
create trigger product_variants_set_updated_at
    before update on app.product_variants
    for each row execute function app.set_updated_at();

-- Row-level security

alter table app.marketplaces enable row level security;

create policy "Anyone signed in can see the marketplaces"
    on app.marketplaces for select to app_api
    using (true);

grant select on app.marketplaces to app_api;

-- Every member can read. Only owners and admins can change data.
do $$
declare
    table_name text;
begin
    foreach table_name in array array[
        'marketplace_connections', 'categories', 'products',
        'product_variants', 'variant_costs', 'marketplace_sku_mappings'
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
