import { real, modoPago, ordenValida } from "@/lib/mp-modo";
import { createHmac, timingSafeEqual } from "node:crypto";
import { prisma } from "@/lib/prisma";
import { obtenerEstadoPago } from "@/lib/mp-estado-order";

function firmaValida(req: Request, id: string, secreto: string) {
  const solicitud = req.headers.get("x-request-id");
  const firma = req.headers.get("x-signature") ?? "";
  const campos = Object.fromEntries(firma.split(",").map(par => par.trim().split("=")));
  const { ts, v1 } = campos;
  if (!solicitud || !/^\d+$/.test(ts) || !/^[a-f0-9]{64}$/i.test(v1)) return false;

  const mensaje = `id:${id.toLowerCase()};request-id:${solicitud};ts:${ts};`;
  const esperada = createHmac("sha256", secreto).update(mensaje).digest();
  return timingSafeEqual(esperada, Buffer.from(v1, "hex"));
}

export async function POST(req: Request) {
  const secreto = process.env.MP_WEBHOOK_SECRET;
  const token = process.env.MP_ACCESS_TOKEN;
  if (!modoPago() || !secreto || !token) return new Response(null, { status: 503 });

  const id = new URL(req.url).searchParams.get("data.id");
  if (!id || !firmaValida(req, id, secreto)) {
    return new Response(null, { status: 401 });
  }

  const mpOrderId = id.toUpperCase();
  const evento = await req.json().catch(() => null);
  if (evento?.type !== "order" || !ordenValida(mpOrderId, evento.live_mode)) {
    return new Response(null, { status: 200 });
  }

  try {
    const pedido = await prisma.pedido.findUnique({
      where: { mpOrderId },
      select: { id: true, total: true },
    });
    if (!pedido) return new Response(null, { status: 200 });

    const respuesta = await fetch(`https://api.mercadopago.com/v1/orders/${mpOrderId}`, {
      headers: { Authorization: `Bearer ${token}` },
      cache: "no-store",
      signal: AbortSignal.timeout(10000),
    });
    if (!respuesta.ok) return new Response(null, { status: 503 });
    const orden = await respuesta.json();
    if (!ordenValida(mpOrderId, orden.live_mode) || (real() && String(orden.user_id) !== process.env.MP_SELLER_ID)) return new Response(null, { status: 200 });
    const estadoPago = obtenerEstadoPago(orden, { ...pedido, mpOrderId });
    if (estadoPago) {
      await prisma.pedido.updateMany({
        where: { id: pedido.id, mpOrderId, total: pedido.total },
        data: { estadoPago: estadoPago as never },
      });
    }
    return new Response(null, { status: 200 });
  } catch {
    console.error("Error al consultar la orden de Mercado Pago", mpOrderId);
    return new Response(null, { status: 503 });
  }
}
