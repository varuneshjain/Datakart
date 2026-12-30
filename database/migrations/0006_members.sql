-- Managing who is in an organization.
--
-- The backend's role may not change organization_members directly. These functions are the
-- only way, and each one checks the caller's role first:
--   * owners and admins can add people, change roles and remove people;
--   * only owners can give or take away the owner and admin roles;
--   * an organization always keeps at least one owner;
--   * anyone can leave, except the last owner.
-- People are added by the email of an existing DataKart account. Sending invitations would
-- need Supabase's service-role key, which DataKart does not hold.

-- Members with their names and emails, for members of that organization only.
create function app.organization_member_list(target_organization uuid)
returns table (user_id uuid, full_name text, email text, role text, joined_at timestamptz)
language plpgsql stable security definer
set search_path = ''
as $$
begin
    if not app.is_member(target_organization) then
        raise exception 'Organization not found' using errcode = 'no_data_found';
    end if;
    return query
        select m.user_id, p.full_name, u.email::text, m.role, m.created_at
        from app.organization_members m
        left join app.profiles p on p.id = m.user_id
        left join auth.users u on u.id = m.user_id
        where m.organization_id = target_organization
        order by array_position(array['owner', 'admin', 'analyst', 'viewer'], m.role), p.full_name, u.email;
end
$$;

-- Raises unless the caller may give `new_role` to, or take a role from, someone holding `old_role`.
create function app.check_role_change(target_organization uuid, old_role text, new_role text)
returns void
language plpgsql stable security definer
set search_path = ''
as $$
begin
    if not app.has_role(target_organization, array['owner', 'admin']) then
        raise exception 'Only owners and admins can manage members' using errcode = 'insufficient_privilege';
    end if;
    if (old_role in ('owner', 'admin') or new_role in ('owner', 'admin'))
       and not app.has_role(target_organization, array['owner']) then
        raise exception 'Only owners can give or change the owner and admin roles'
            using errcode = 'insufficient_privilege';
    end if;
end
$$;

-- Raises if `member` is the organization's only owner.
create function app.check_not_last_owner(target_organization uuid, member uuid)
returns void
language plpgsql stable security definer
set search_path = ''
as $$
begin
    if exists (select 1 from app.organization_members
               where organization_id = target_organization and user_id = member and role = 'owner')
       and (select count(*) from app.organization_members
            where organization_id = target_organization and role = 'owner') = 1 then
        raise exception 'A business needs at least one owner. Make someone else an owner first.'
            using errcode = 'check_violation';
    end if;
end
$$;

create function app.add_member(target_organization uuid, member_email text, member_role text)
returns uuid
language plpgsql security definer
set search_path = ''
as $$
declare
    found_id uuid;
begin
    if member_role not in ('owner', 'admin', 'analyst', 'viewer') then
        raise exception 'Unknown role' using errcode = 'invalid_parameter_value';
    end if;
    perform app.check_role_change(target_organization, null, member_role);
    select id into found_id from auth.users where lower(email) = lower(btrim(member_email)) limit 1;
    if found_id is null then
        raise exception 'No DataKart account uses that email. Ask them to sign up first, then add them.'
            using errcode = 'no_data_found';
    end if;
    if not exists (select 1 from app.profiles where id = found_id) then
        raise exception 'That person has an account but has not finished setting it up. Ask them to sign in once.'
            using errcode = 'no_data_found';
    end if;
    insert into app.organization_members (organization_id, user_id, role)
    values (target_organization, found_id, member_role);
    return found_id;
end
$$;

create function app.change_member_role(target_organization uuid, member uuid, new_role text)
returns void
language plpgsql security definer
set search_path = ''
as $$
declare
    old_role text;
begin
    if new_role not in ('owner', 'admin', 'analyst', 'viewer') then
        raise exception 'Unknown role' using errcode = 'invalid_parameter_value';
    end if;
    select role into old_role from app.organization_members
    where organization_id = target_organization and user_id = member;
    if old_role is null then
        raise exception 'Member not found' using errcode = 'no_data_found';
    end if;
    perform app.check_role_change(target_organization, old_role, new_role);
    if new_role <> 'owner' then
        perform app.check_not_last_owner(target_organization, member);
    end if;
    update app.organization_members set role = new_role
    where organization_id = target_organization and user_id = member;
end
$$;

create function app.remove_member(target_organization uuid, member uuid)
returns void
language plpgsql security definer
set search_path = ''
as $$
declare
    old_role text;
begin
    select role into old_role from app.organization_members
    where organization_id = target_organization and user_id = member;
    if old_role is null then
        raise exception 'Member not found' using errcode = 'no_data_found';
    end if;
    -- Leaving needs no special role; removing someone else does.
    if member <> app.current_user_id() then
        perform app.check_role_change(target_organization, old_role, null);
    end if;
    perform app.check_not_last_owner(target_organization, member);
    delete from app.organization_members where organization_id = target_organization and user_id = member;
end
$$;

revoke execute on function app.organization_member_list(uuid), app.check_role_change(uuid, text, text),
    app.check_not_last_owner(uuid, uuid), app.add_member(uuid, text, text),
    app.change_member_role(uuid, uuid, text), app.remove_member(uuid, uuid) from public;
grant execute on function app.organization_member_list(uuid), app.add_member(uuid, text, text),
    app.change_member_role(uuid, uuid, text), app.remove_member(uuid, uuid) to app_api;
