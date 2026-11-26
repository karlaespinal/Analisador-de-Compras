import { createClient } from "https://esm.sh/@supabase/supabase-js@2";

const corsHeaders = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Headers": "authorization, x-client-info, apikey, content-type",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};

Deno.serve(async (request: Request) => {
  if (request.method === "OPTIONS") {
    return new Response("ok", { headers: corsHeaders });
  }
  if (request.method !== "POST") {
    return Response.json({ error: "Método no permitido." }, { status: 405, headers: corsHeaders });
  }

  const authorization = request.headers.get("Authorization");
  const supabaseUrl = Deno.env.get("SUPABASE_URL");
  const anonKey = Deno.env.get("SUPABASE_ANON_KEY");
  const serviceRoleKey = Deno.env.get("SUPABASE_SERVICE_ROLE_KEY");
  if (!authorization || !supabaseUrl || !anonKey || !serviceRoleKey) {
    return Response.json({ error: "Configuración de invitaciones incompleta." }, { status: 401, headers: corsHeaders });
  }

  try {
    const body = await request.json();
    const companyId = String(body.empresa_id ?? "");
    const email = String(body.email ?? "").trim().toLowerCase();
    const fullName = String(body.nombre ?? "").trim();
    const role = String(body.rol ?? "usuario_estandar");
    const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
    if (!uuidPattern.test(companyId) || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) || !fullName || fullName.length > 120) {
      return Response.json({ error: "Empresa, nombre o correo inválido." }, { status: 400, headers: corsHeaders });
    }
    if (!["admin_empresa", "analista", "usuario_estandar"].includes(role)) {
      return Response.json({ error: "Rol no permitido." }, { status: 400, headers: corsHeaders });
    }

    const token = authorization.replace(/^Bearer\s+/i, "");
    const userClient = createClient(supabaseUrl, anonKey, {
      global: { headers: { Authorization: `Bearer ${token}` } },
      auth: { persistSession: false, autoRefreshToken: false },
    });
    const { data: userData, error: userError } = await userClient.auth.getUser(token);
    if (userError || !userData.user || !userData.user.email_confirmed_at) {
      return Response.json({ error: "Sesión inválida o correo sin confirmar." }, { status: 401, headers: corsHeaders });
    }

    const { data: puedeAdministrar, error: permisoError } = await userClient.rpc(
      "es_admin_empresa", { p_empresa_id: companyId },
    );
    if (permisoError || puedeAdministrar !== true) {
      return Response.json({ error: "No tienes permisos para invitar usuarios a esta empresa." }, { status: 403, headers: corsHeaders });
    }

    const adminClient = createClient(supabaseUrl, serviceRoleKey, {
      auth: { persistSession: false, autoRefreshToken: false },
    });
    const { data: invited, error: inviteError } = await adminClient.auth.admin.inviteUserByEmail(email, {
      data: { full_name: fullName },
    });
    if (inviteError || !invited.user) {
      return Response.json({ error: "No se pudo enviar la invitación. Verifica si el correo ya tiene una cuenta." }, { status: 409, headers: corsHeaders });
    }
    const { data: roleRow, error: roleError } = await adminClient
      .from("roles").select("id").eq("codigo", role).eq("alcance", "empresa").single();
    if (roleError || !roleRow) {
      await adminClient.auth.admin.deleteUser(invited.user.id);
      return Response.json({ error: "El rol solicitado no está configurado." }, { status: 500, headers: corsHeaders });
    }
    const { error: insertError } = await adminClient.from("empresa_usuarios").upsert({
      empresa_id: companyId,
      usuario_id: invited.user.id,
      rol_id: roleRow.id,
      activo: true,
      creado_por: userData.user.id,
    }, { onConflict: "empresa_id,usuario_id" });
    if (insertError) {
      await adminClient.auth.admin.deleteUser(invited.user.id);
      return Response.json({ error: "No se pudo asociar la invitación a la empresa." }, { status: 500, headers: corsHeaders });
    }

    return Response.json({ ok: true }, { status: 200, headers: corsHeaders });
  } catch {
    return Response.json({ error: "Solicitud de invitación inválida." }, { status: 400, headers: corsHeaders });
  }
});