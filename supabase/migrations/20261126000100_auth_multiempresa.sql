-- AREX: autenticación, membresías de empresa y permisos RLS.
-- Ejecutar una vez en Supabase SQL Editor o mediante Supabase CLI.

begin;

create table if not exists public.roles (
    id uuid primary key default gen_random_uuid(),
    codigo text not null unique,
    nombre text not null,
    alcance text not null check (alcance in ('global', 'empresa')),
    created_at timestamptz not null default now()
);

insert into public.roles (codigo, nombre, alcance) values
    ('superadmin_arex', 'Superadministrador AREX', 'global'),
    ('admin_empresa', 'Administrador de empresa', 'empresa'),
    ('analista', 'Analista', 'empresa'),
    ('usuario_estandar', 'Usuario estándar', 'empresa')
on conflict (codigo) do update set nombre = excluded.nombre, alcance = excluded.alcance;

create table if not exists public.empresas (
    id uuid primary key default gen_random_uuid(),
    nombre text not null check (length(btrim(nombre)) between 2 and 160),
    pais text not null check (length(btrim(pais)) between 2 and 100),
    nombre_comercial text check (nombre_comercial is null or length(btrim(nombre_comercial)) <= 160),
    nombre_normalizado text generated always as (lower(btrim(nombre))) stored,
    pais_normalizado text generated always as (lower(btrim(pais))) stored,
    creada_por uuid references auth.users(id) on delete set null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint empresas_nombre_pais_unico unique (nombre_normalizado, pais_normalizado)
);

create table if not exists public.perfiles (
    usuario_id uuid primary key references auth.users(id) on delete cascade,
    nombre_completo text not null default '',
    email text not null default '',
    rol_global_id uuid references public.roles(id) on delete restrict,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.empresa_usuarios (
    empresa_id uuid not null references public.empresas(id) on delete cascade,
    usuario_id uuid not null references auth.users(id) on delete cascade,
    rol_id uuid not null references public.roles(id) on delete restrict,
    activo boolean not null default true,
    creado_por uuid references auth.users(id) on delete set null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    primary key (empresa_id, usuario_id)
);

create index if not exists empresa_usuarios_usuario_activo_idx
    on public.empresa_usuarios (usuario_id, activo);
create index if not exists empresa_usuarios_empresa_rol_idx
    on public.empresa_usuarios (empresa_id, rol_id, activo);

create table if not exists public.suscripciones (
    id uuid primary key default gen_random_uuid(),
    empresa_id uuid not null unique references public.empresas(id) on delete cascade,
    plan_codigo text not null default 'free',
    estado text not null default 'trial' check (estado in ('trial', 'active', 'past_due', 'cancelled', 'expired')),
    inicia_en timestamptz,
    termina_en timestamptz,
    proveedor_externo text,
    referencia_externa text,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists public.preferencias_usuario (
    usuario_id uuid not null references auth.users(id) on delete cascade,
    empresa_id uuid not null references public.empresas(id) on delete cascade,
    preferencias jsonb not null default '{}'::jsonb check (jsonb_typeof(preferencias) = 'object'),
    updated_at timestamptz not null default now(),
    primary key (usuario_id, empresa_id)
);

create or replace function public.es_superadministrador()
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
    select exists (
        select 1
        from public.perfiles p
        join public.roles r on r.id = p.rol_global_id
        where p.usuario_id = (select auth.uid())
          and r.codigo = 'superadmin_arex'
          and r.alcance = 'global'
    );
$$;

create or replace function public.es_miembro_empresa(p_empresa_id uuid)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
    select public.es_superadministrador() or exists (
        select 1
        from public.empresa_usuarios eu
        where eu.empresa_id = p_empresa_id
          and eu.usuario_id = (select auth.uid())
          and eu.activo
    );
$$;

create or replace function public.es_admin_empresa(p_empresa_id uuid)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
    select public.es_superadministrador() or exists (
        select 1
        from public.empresa_usuarios eu
        join public.roles r on r.id = eu.rol_id
        where eu.empresa_id = p_empresa_id
          and eu.usuario_id = (select auth.uid())
          and eu.activo
          and r.codigo = 'admin_empresa'
          and r.alcance = 'empresa'
    );
$$;

create or replace function public.provisionar_usuario_arex()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
declare
    v_nombre text;
    v_empresa text;
    v_pais text;
    v_empresa_id uuid;
    v_rol_id uuid;
begin
    v_nombre := coalesce(nullif(btrim(new.raw_user_meta_data ->> 'full_name'), ''), '');

    insert into public.perfiles (usuario_id, nombre_completo, email)
    values (new.id, v_nombre, lower(coalesce(new.email, '')))
    on conflict (usuario_id) do update
        set nombre_completo = excluded.nombre_completo,
            email = excluded.email,
            updated_at = now();

    v_empresa := nullif(btrim(new.raw_user_meta_data ->> 'company_name'), '');
    v_pais := nullif(btrim(new.raw_user_meta_data ->> 'country'), '');
    if v_empresa is null and v_pais is null then
        return new;
    end if;
    if v_empresa is null or v_pais is null then
        raise exception 'Para crear una empresa se requiere nombre y país.';
    end if;

    insert into public.empresas (nombre, pais, nombre_comercial, creada_por)
    values (
        v_empresa,
        v_pais,
        nullif(btrim(new.raw_user_meta_data ->> 'company_trade_name'), ''),
        new.id
    )
    returning id into v_empresa_id;

    select id into v_rol_id from public.roles
    where codigo = 'admin_empresa' and alcance = 'empresa';
    if v_rol_id is null then
        raise exception 'No está configurado el rol administrador de empresa.';
    end if;

    insert into public.empresa_usuarios (empresa_id, usuario_id, rol_id, creado_por)
    values (v_empresa_id, new.id, v_rol_id, new.id);

    insert into public.suscripciones (empresa_id, plan_codigo, estado, inicia_en)
    values (v_empresa_id, 'free', 'trial', now());
    return new;
end;
$$;

drop trigger if exists arex_provisionar_usuario on auth.users;
create trigger arex_provisionar_usuario
    after insert on auth.users
    for each row execute function public.provisionar_usuario_arex();

create or replace function public.sincronizar_email_perfil_arex()
returns trigger
language plpgsql
security definer
set search_path = ''
as $$
begin
    update public.perfiles
    set email = lower(coalesce(new.email, '')),
        updated_at = now()
    where usuario_id = new.id;
    return new;
end;
$$;

drop trigger if exists arex_sincronizar_email_perfil on auth.users;
create trigger arex_sincronizar_email_perfil
    after update of email on auth.users
    for each row when (old.email is distinct from new.email)
    execute function public.sincronizar_email_perfil_arex();

create or replace function public.administrar_miembro_empresa(
    p_empresa_id uuid,
    p_email text,
    p_rol_codigo text,
    p_activo boolean default true
)
returns uuid
language plpgsql
security definer
set search_path = ''
as $$
declare
    v_usuario_id uuid;
    v_rol_id uuid;
    v_rol_anterior text;
    v_admins_restantes integer;
begin
    if (select auth.uid()) is null then
        raise exception 'Se requiere una sesión autenticada.' using errcode = '42501';
    end if;
    perform 1 from public.empresas where id = p_empresa_id for update;
    if not public.es_admin_empresa(p_empresa_id) then
        raise exception 'No tienes permiso para administrar usuarios de esta empresa.' using errcode = '42501';
    end if;
    if p_rol_codigo not in ('admin_empresa', 'analista', 'usuario_estandar') then
        raise exception 'El rol solicitado no está permitido.' using errcode = '22023';
    end if;

    select u.id into v_usuario_id
    from auth.users u
    where lower(u.email) = lower(btrim(p_email))
      and u.email_confirmed_at is not null;
    if v_usuario_id is null then
        raise exception 'No existe una cuenta confirmada para ese correo.' using errcode = 'P0002';
    end if;

    select r.id into v_rol_id
    from public.roles r
    where r.codigo = p_rol_codigo and r.alcance = 'empresa';
    if v_rol_id is null then
        raise exception 'Rol de empresa inválido.' using errcode = '22023';
    end if;

    select r.codigo into v_rol_anterior
    from public.empresa_usuarios eu
    join public.roles r on r.id = eu.rol_id
    where eu.empresa_id = p_empresa_id and eu.usuario_id = v_usuario_id and eu.activo;

    if v_rol_anterior = 'admin_empresa' and (p_rol_codigo <> 'admin_empresa' or not p_activo) then
        select count(*) into v_admins_restantes
        from public.empresa_usuarios eu
        join public.roles r on r.id = eu.rol_id
        where eu.empresa_id = p_empresa_id
          and eu.activo
          and r.codigo = 'admin_empresa'
          and eu.usuario_id <> v_usuario_id;
        if v_admins_restantes = 0 then
            raise exception 'La empresa debe conservar al menos un administrador.' using errcode = '23514';
        end if;
    end if;

    insert into public.empresa_usuarios (empresa_id, usuario_id, rol_id, activo, creado_por)
    values (p_empresa_id, v_usuario_id, v_rol_id, coalesce(p_activo, true), (select auth.uid()))
    on conflict (empresa_id, usuario_id) do update
        set rol_id = excluded.rol_id,
            activo = excluded.activo,
            updated_at = now();
    return v_usuario_id;
end;
$$;

alter table public.roles enable row level security;
alter table public.empresas enable row level security;
alter table public.perfiles enable row level security;
alter table public.empresa_usuarios enable row level security;
alter table public.suscripciones enable row level security;
alter table public.preferencias_usuario enable row level security;

drop policy if exists roles_authenticated_read on public.roles;
create policy roles_authenticated_read on public.roles
    for select to authenticated using (true);

drop policy if exists empresas_member_read on public.empresas;
create policy empresas_member_read on public.empresas
    for select to authenticated using (public.es_miembro_empresa(id));
drop policy if exists empresas_admin_update on public.empresas;
create policy empresas_admin_update on public.empresas
    for update to authenticated
    using (public.es_admin_empresa(id))
    with check (public.es_admin_empresa(id));

drop policy if exists perfiles_member_read on public.perfiles;
create policy perfiles_member_read on public.perfiles
    for select to authenticated
    using (
        usuario_id = (select auth.uid())
        or public.es_superadministrador()
        or exists (
            select 1 from public.empresa_usuarios eu
            where eu.usuario_id = perfiles.usuario_id
              and public.es_admin_empresa(eu.empresa_id)
        )
    );

drop policy if exists empresa_usuarios_member_read on public.empresa_usuarios;
create policy empresa_usuarios_member_read on public.empresa_usuarios
    for select to authenticated
    using (
        usuario_id = (select auth.uid())
        or public.es_admin_empresa(empresa_id)
        or public.es_superadministrador()
    );

drop policy if exists suscripciones_member_read on public.suscripciones;
create policy suscripciones_member_read on public.suscripciones
    for select to authenticated using (public.es_miembro_empresa(empresa_id));

drop policy if exists preferencias_owner_company_all on public.preferencias_usuario;
create policy preferencias_owner_company_all on public.preferencias_usuario
    for all to authenticated
    using (usuario_id = (select auth.uid()) and public.es_miembro_empresa(empresa_id))
    with check (usuario_id = (select auth.uid()) and public.es_miembro_empresa(empresa_id));

revoke all on table public.roles, public.empresas, public.perfiles,
    public.empresa_usuarios, public.suscripciones, public.preferencias_usuario
    from anon, authenticated;
grant select on table public.roles, public.empresas, public.perfiles,
    public.empresa_usuarios, public.suscripciones to authenticated;
grant update on table public.empresas to authenticated;
grant select, insert, update, delete on table public.preferencias_usuario to authenticated;

revoke all on function public.es_superadministrador() from public, anon;
revoke all on function public.es_miembro_empresa(uuid) from public, anon;
revoke all on function public.es_admin_empresa(uuid) from public, anon;
revoke all on function public.provisionar_usuario_arex() from public, anon, authenticated;
revoke all on function public.sincronizar_email_perfil_arex() from public, anon, authenticated;
revoke all on function public.administrar_miembro_empresa(uuid, text, text, boolean) from public, anon;
grant execute on function public.es_superadministrador() to authenticated;
grant execute on function public.es_miembro_empresa(uuid) to authenticated;
grant execute on function public.es_admin_empresa(uuid) to authenticated;
grant execute on function public.administrar_miembro_empresa(uuid, text, text, boolean) to authenticated;
grant execute on function public.provisionar_usuario_arex() to supabase_auth_admin;
grant execute on function public.sincronizar_email_perfil_arex() to supabase_auth_admin;

commit;