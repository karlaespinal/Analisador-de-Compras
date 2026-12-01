begin;

create or replace function public.panel_control_listar_usuarios()
returns jsonb
language plpgsql
stable
security definer
set search_path = ''
as $function$
begin
    if not public.es_superadministrador() then
        raise exception 'Se requiere el rol de superadministrador.' using errcode = '42501';
    end if;

    return (
        with cuentas as (
            select
                au.id as usuario_id,
                coalesce(
                    nullif(pg_catalog.btrim(p.nombre_completo), ''),
                    nullif(au.raw_user_meta_data ->> 'full_name', ''),
                    '—'
                ) as nombre,
                coalesce(nullif(au.email, ''), nullif(p.email, ''), '—') as email,
                coalesce(au.banned_until > pg_catalog.statement_timestamp(), false) as bloqueado,
                au.last_sign_in_at as ultimo_inicio_sesion,
                rg.codigo as rol_global,
                exists (
                    select 1
                    from public.empresa_usuarios eu
                    where eu.usuario_id = au.id and eu.activo
                ) as membresia_activa
            from auth.users au
            left join public.perfiles p on p.usuario_id = au.id
            left join public.roles rg on rg.id = p.rol_global_id
        ), usuarios as (
            select
                c.*,
                datos.empresas,
                datos.roles
            from cuentas c
            left join lateral (
                select
                    pg_catalog.string_agg(
                        distinct coalesce(nullif(e.nombre_comercial, ''), e.nombre),
                        ', ' order by coalesce(nullif(e.nombre_comercial, ''), e.nombre)
                    ) as empresas,
                    pg_catalog.string_agg(distinct r.nombre, ', ' order by r.nombre) as roles
                from public.empresa_usuarios eu
                join public.empresas e on e.id = eu.empresa_id
                join public.roles r on r.id = eu.rol_id
                where eu.usuario_id = c.usuario_id
            ) datos on true
        )
        select pg_catalog.jsonb_build_object(
            'totales', (
                select pg_catalog.jsonb_build_object(
                    'total', count(*),
                    'activos', count(*) filter (
                        where not c.bloqueado
                          and (c.rol_global = 'superadmin_arex' or c.membresia_activa)
                    ),
                    'bloqueados', count(*) filter (where c.bloqueado),
                    'recientes', count(*) filter (
                        where c.ultimo_inicio_sesion >= pg_catalog.statement_timestamp() - interval '24 hours'
                    )
                )
                from cuentas c
            ),
            'usuarios', coalesce((
                select pg_catalog.jsonb_agg(
                    pg_catalog.jsonb_build_object(
                        'usuario_id', u.usuario_id,
                        'nombre', u.nombre,
                        'email', u.email,
                        'empresa', coalesce(u.empresas, '—'),
                        'rol', coalesce(
                            pg_catalog.concat_ws(
                                ', ',
                                case when u.rol_global = 'superadmin_arex' then 'Superadministrador AREX' end,
                                nullif(u.roles, '')
                            ),
                            '—'
                        ),
                        'estado', case
                            when u.bloqueado then 'Bloqueado'
                            when u.rol_global = 'superadmin_arex' or u.membresia_activa then 'Activo'
                            else 'Sin membresía activa'
                        end,
                        'bloqueado', u.bloqueado,
                        'ultimo_inicio_sesion', u.ultimo_inicio_sesion
                    ) order by pg_catalog.lower(u.nombre), u.email
                )
                from usuarios u
            ), '[]'::jsonb),
            'por_empresa', coalesce((
                select pg_catalog.jsonb_agg(
                    pg_catalog.jsonb_build_object(
                        'empresa', datos.empresa,
                        'usuarios', datos.usuarios,
                        'bloqueados', datos.bloqueados
                    ) order by datos.empresa
                )
                from (
                    select
                        coalesce(nullif(e.nombre_comercial, ''), e.nombre) as empresa,
                        count(distinct c.usuario_id) as usuarios,
                        count(distinct c.usuario_id) filter (where c.bloqueado) as bloqueados
                    from public.empresa_usuarios eu
                    join public.empresas e on e.id = eu.empresa_id
                    join cuentas c on c.usuario_id = eu.usuario_id
                    where eu.activo
                    group by e.id, e.nombre, e.nombre_comercial
                ) datos
            ), '[]'::jsonb),
            'por_rol', coalesce((
                select pg_catalog.jsonb_agg(
                    pg_catalog.jsonb_build_object(
                        'rol', datos.rol,
                        'usuarios', datos.usuarios,
                        'bloqueados', datos.bloqueados
                    ) order by datos.rol
                )
                from (
                    select
                        r.nombre as rol,
                        count(distinct eu.usuario_id) as usuarios,
                        count(distinct eu.usuario_id) filter (where c.bloqueado) as bloqueados
                    from public.roles r
                    left join public.empresa_usuarios eu on eu.rol_id = r.id and eu.activo
                    left join cuentas c on c.usuario_id = eu.usuario_id
                    where r.alcance = 'empresa'
                    group by r.id, r.nombre
                    union all
                    select
                        r.nombre as rol,
                        count(distinct c.usuario_id) as usuarios,
                        count(distinct c.usuario_id) filter (where c.bloqueado) as bloqueados
                    from public.roles r
                    left join cuentas c on c.rol_global = r.codigo
                    where r.codigo = 'superadmin_arex' and r.alcance = 'global'
                    group by r.id, r.nombre
                ) datos
            ), '[]'::jsonb)
        )
    );
end;
$function$;

create or replace function public.panel_control_validar_cambio_bloqueo(
    p_usuario_id uuid,
    p_bloquear boolean
)
returns boolean
language plpgsql
security definer
set search_path = ''
as $function$
declare
    v_usuario_existe boolean;
    v_usuario_bloqueado boolean;
    v_es_superadministrador boolean;
    v_superadministradores_activos integer;
begin
    if not public.es_superadministrador() then
        raise exception 'Se requiere el rol de superadministrador.' using errcode = '42501';
    end if;
    if p_usuario_id is null or p_bloquear is null then
        raise exception 'La acción solicitada no es válida.' using errcode = '22023';
    end if;

    select
        true,
        coalesce(au.banned_until > pg_catalog.statement_timestamp(), false),
        exists (
            select 1
            from public.perfiles p
            join public.roles r on r.id = p.rol_global_id
            where p.usuario_id = au.id
              and r.codigo = 'superadmin_arex'
              and r.alcance = 'global'
        )
    into v_usuario_existe, v_usuario_bloqueado, v_es_superadministrador
    from auth.users au
    where au.id = p_usuario_id;

    if not coalesce(v_usuario_existe, false) then
        raise exception 'No existe el usuario indicado.' using errcode = 'P0002';
    end if;

    if p_bloquear and p_usuario_id = (select auth.uid()) then
        raise exception 'No puedes bloquear tu propia cuenta.' using errcode = '23514';
    end if;

    if p_bloquear and v_es_superadministrador and not v_usuario_bloqueado then
        select count(*) into v_superadministradores_activos
        from auth.users au
        join public.perfiles p on p.usuario_id = au.id
        join public.roles r on r.id = p.rol_global_id
        where r.codigo = 'superadmin_arex'
          and r.alcance = 'global'
          and not coalesce(au.banned_until > pg_catalog.statement_timestamp(), false);

        if v_superadministradores_activos <= 1 then
            raise exception 'No puedes bloquear al último superadministrador activo.' using errcode = '23514';
        end if;
    end if;

    return true;
end;
$function$;

create or replace function public.arex_usuario_actual_bloqueado()
returns boolean
language plpgsql
stable
security definer
set search_path = ''
as $function$
declare
    v_usuario_id uuid := (select auth.uid());
begin
    if v_usuario_id is null then
        raise exception 'Se requiere una sesión autenticada.' using errcode = '42501';
    end if;

    return exists (
        select 1
        from auth.users au
        where au.id = v_usuario_id
          and au.banned_until > pg_catalog.statement_timestamp()
    );
end;
$function$;

revoke all on function public.panel_control_listar_usuarios() from public, anon;
revoke all on function public.panel_control_validar_cambio_bloqueo(uuid, boolean) from public, anon;
revoke all on function public.arex_usuario_actual_bloqueado() from public, anon;
grant execute on function public.panel_control_listar_usuarios() to authenticated;
grant execute on function public.panel_control_validar_cambio_bloqueo(uuid, boolean) to authenticated;
grant execute on function public.arex_usuario_actual_bloqueado() to authenticated;

commit;