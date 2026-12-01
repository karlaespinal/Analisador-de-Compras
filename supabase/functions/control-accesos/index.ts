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
    return Response.json({ error: "Servicio de control no configurado." }, { status: 503, headers: corsHeaders });
  }

  try {
    const body = await request.json();
    const usuarioId = String(body?.usuario_id ?? "");
    const bloquear = body?.bloquear;
    const uuidPattern = /^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;
    if (!uuidPattern.test(usuarioId) || typeof bloquear !== "boolean") {
      return Response.json({ error: "Usuario o acción inválidos." }, { status: 400, headers: corsHeaders });
    }

    const token = authorization.replace(/^Bearer\s+/i, "");
    if (!token || token === authorization) {
      return Response.json({ error: "Sesión inválida." }, { status: 401, headers: corsHeaders });
    }
    const userClient = createClient(supabaseUrl, anonKey, {
      global: { headers: { Authorization: `Bearer ${token}` } },
      auth: { persistSession: false, autoRefreshToken: false },
    });
    const { data: userData, error: userError } = await userClient.auth.getUser(token);
    if (userError || !userData.user || !userData.user.email_confirmed_at) {
      return Response.json({ error: "Sesión inválida o correo sin confirmar." }, { status: 401, headers: corsHeaders });
    }

    const { data: esSuperadministrador, error: rolError } = await userClient.rpc("es_superadministrador");
    if (rolError || esSuperadministrador !== true) {
      return Response.json({ error: "Se requiere el rol de superadministrador." }, { status: 403, headers: corsHeaders });
    }
    const { error: validacionError } = await userClient.rpc("panel_control_validar_cambio_bloqueo", {
      p_usuario_id: usuarioId,
      p_bloquear: bloquear,
    });
    if (validacionError) {
      return Response.json({
        error: "No se puede aplicar el cambio: no bloquees tu propia cuenta ni al último superadministrador activo.",
      }, { status: 409, headers: corsHeaders });
    }

    const adminClient = createClient(supabaseUrl, serviceRoleKey, {
      auth: { persistSession: false, autoRefreshToken: false },
    });
    const { error: cambioError } = await adminClient.auth.admin.updateUserById(usuarioId, {
      ban_duration: bloquear ? "876000h" : "none",
    });
    if (cambioError) {
      return Response.json({ error: "Supabase Auth no pudo actualizar el acceso." }, { status: 502, headers: corsHeaders });
    }

    return Response.json({ ok: true }, { status: 200, headers: corsHeaders });
  } catch {
    return Response.json({ error: "Solicitud de control inválida." }, { status: 400, headers: corsHeaders });
  }
});