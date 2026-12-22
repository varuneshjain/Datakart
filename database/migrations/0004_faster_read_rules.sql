-- Faster read rules.
--
-- The old rule called app.is_member() once for every row, which made the
-- dashboard take seconds. The new rule looks up the user's businesses once
-- per query and then compares each row against that list. Who can read what
-- does not change: a row is visible only to members of its business.

create function app.member_organization_ids() returns uuid[]
language sql stable security definer
set search_path = ''
as $$
    select coalesce(array_agg(organization_id), '{}')
    from app.organization_members
    where user_id = app.current_user_id()
$$;

revoke all on function app.member_organization_ids() from public;
grant execute on function app.member_organization_ids() to app_api;

do $$
declare
    table_name text;
begin
    foreach table_name in array array[
        'categories', 'products', 'product_variants', 'variant_costs',
        'marketplace_connections', 'marketplace_sku_mappings',
        'import_batches', 'import_errors', 'customers', 'orders', 'order_items',
        'returns', 'inventory', 'inventory_snapshots', 'settlements', 'expenses'
    ]
    loop
        execute format('drop policy "Members can read" on app.%I', table_name);
        execute format(
            'create policy "Members can read" on app.%I for select to app_api '
            'using (organization_id = any ((select app.member_organization_ids())::uuid[]))',
            table_name
        );
    end loop;
end
$$;
