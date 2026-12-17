import { real, modoPago, ordenValida } from "@/lib/mp-modo";
import { prisma } from "@/lib/prisma";
import { verificarEnlace } from "@/lib/retorno-prueba";
import { obtenerEstadoPago } from "@/lib/mp-estado-order";

export const dynamic = "force-dynamic";

function pantalla(titulo: string, mensaje: string, status: number, pedido?: {id:number; total:number; estadoPago:string | null}) {
  const pagado = pedido?.estadoPago === "PAGADO";
  const terminal = ["RECHAZADO", "CANCELADO", "REEMBOLSADO", "REEMBOLSO_PARCIAL", "CONTRACARGO"].includes(pedido?.estadoPago ?? "");
  const icono = pagado ? "✓" : terminal ? "!" : pedido ? "…" : "?";
  const importe = pedido && new Intl.NumberFormat("es-MX", { style:"currency", currency:"MXN" }).format(pedido.total);
  return new Response(`<!doctype html>
<html lang="es-MX"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>${titulo} · Pastelería Abuelito</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#f8f5ef;color:#213b33;font:16px/1.55 system-ui,sans-serif}
main{width:min(92%,470px);margin:8vh auto;text-align:center}
header{font:bold 25px Georgia,serif;margin-bottom:25px}
article{background:white;border:1px solid #e9e4da;border-radius:24px;padding:32px 7%;box-shadow:0 12px 36px #34270e0a}
small{letter-spacing:2px;font-size:11px;font-weight:750;color:#795d3c}
b{display:grid;place-items:center;margin:20px auto;width:68px;height:68px;border-radius:50%;font-size:36px;
background:${pagado?'#dcf6ea;color:#096448':terminal?'#fee4e2;color:#9b1c1c':'#fff1cd;color:#805200'}}
h1{font-size:clamp(24px,6vw,30px);line-height:1.2;margin:12px 0}
p,footer{color:#53645f}section{display:flex;justify-content:space-between;gap:10px;flex-wrap:wrap;padding:18px 0;border-block:1px dashed #d8ded9;margin:24px 0}
a{display:block;background:#125d47;color:white;border-radius:12px;text-decoration:none;padding:14px;font-weight:650}
footer{margin-top:22px;font-size:14px}
</style></head><body><main><header>Pastelería Abuelito</header>
<article><small>${real() ? "TU COMPRA" : "COMPRA DE PRUEBA"}</small><b aria-hidden="true">${icono}</b>
<h1>${titulo}</h1><p>${mensaje}</p>
${pedido ? `<section><span>Pedido #${pedido.id}</span><strong>${importe} MXN</strong></section>` : ''}
${pagado || terminal ? '<a href="/catalogo">Volver al catálogo</a>' :
status !== 404 ? '<a href="?actualizar=1">Actualizar estado</a>' : ''}
</article><footer>Mercado Pago${real() ? "" : " · Entorno de prueba<br>Esta prueba no genera un cobro real."}</footer>
</main></body></html>`, {status, headers:{
    "Content-Type":"text/html; charset=utf-8", "Cache-Control":"private, no-store",
    "Referrer-Policy":"no-referrer", "X-Abuelito":real() ? "produccion" : "prueba-v3",
    "Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"
  }});
}

export async function GET(req: Request) {
  if (!modoPago())
    return new Response(null,{status:404});
  try {
    const db = new URL(process.env.DATABASE_URL ?? "");
    if (!real() && (!["localhost","127.0.0.1"].includes(db.hostname) || db.port !== "5433" || db.pathname !== "/abuelito"))
      return new Response(null,{status:404});
    const id = verificarEnlace((real() ? new URL(req.url).searchParams.get("pedido") : req.headers.get("x-pedido")) ?? "");
    const pedido = id && await prisma.pedido.findFirst({
      where: {id},
      select: {id:true, total:true, estadoPago:true, mpOrderId:true}
    });
    if (!pedido || !pedido.estadoPago || !pedido.mpOrderId || !ordenValida(pedido.mpOrderId, undefined)) return pantalla("Enlace inválido o vencido", "Consulta el estado con la pastelería antes de volver a pagar.", 404);
    const mpOrderId = pedido.mpOrderId;
    const token = process.env.MP_ACCESS_TOKEN;
    if (token) {
      const respuesta = await fetch(
        `https://api.mercadopago.com/v1/orders/${mpOrderId}`,
        { headers: { Authorization: `Bearer ${token}` }, cache: "no-store", signal: AbortSignal.timeout(8000) }
      );
      if (respuesta.ok) {
        const orden = await respuesta.json();
        if (ordenValida(mpOrderId, orden.live_mode) && (!real() || String(orden.user_id) === process.env.MP_SELLER_ID)) {
          const estadoPago = obtenerEstadoPago(orden, { id: pedido.id, total: pedido.total, mpOrderId });
          if (estadoPago) {
            await prisma.pedido.updateMany({
              where: { id: pedido.id, mpOrderId, total: pedido.total },
              data: { estadoPago: estadoPago as never },
            });
            pedido.estadoPago = estadoPago as typeof pedido.estadoPago;
          }
        }
      }
    }
    if (pedido.estadoPago === "PAGADO")
      return pantalla("Pago confirmado", "Gracias por tu compra. Registramos el pago de tu pedido.", 200, pedido);
    const pantallas: Record<string, [string, string]> = {
      RECHAZADO: ["Pago rechazado", "Mercado Pago rechazó este intento. Puedes volver al catálogo y probar con otro medio de pago."],
      CANCELADO: ["Pago cancelado", "La orden se canceló o venció. Puedes iniciar un nuevo intento desde el catálogo."],
      REEMBOLSO_PARCIAL: ["Reembolso parcial", "Mercado Pago registró una devolución parcial para este pedido."],
      REEMBOLSADO: ["Pago reembolsado", "Mercado Pago registró la devolución total de este pedido."],
      CONTRACARGO: ["Pago en disputa", "Mercado Pago reportó una disputa relacionada con este pedido."],
      PROCESANDO: ["Pago en revisión", "Mercado Pago está procesando el pago. Actualiza el estado en unos segundos."],
      REQUIERE_ACCION: ["Acción pendiente", "Mercado Pago requiere completar una acción para resolver el pago."],
    };
    const detalle = pantallas[pedido.estadoPago ?? ""];
    if (detalle) return pantalla(detalle[0], detalle[1], 200, pedido);
    const aviso = (real() ? new URL(req.url).searchParams.get("retorno") : req.headers.get("x-retorno")) === "error"
      ? "El checkout informó un problema. Mercado Pago aún no confirma el estado final."
      : "Mercado Pago aún no confirma el pago.";
    return pantalla("Pago pendiente", aviso + " Actualiza en unos segundos sin repetir el pago.", 200, pedido);
  } catch {
    return pantalla("Consulta no disponible", "Intenta actualizar en unos segundos. Evita repetir el pago.", 503);
  }
}
