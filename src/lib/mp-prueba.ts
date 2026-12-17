import { real, ordenValida, tienda } from "@/lib/mp-modo";
import { enlacePedido } from "./retorno-prueba";
import { MercadoPagoConfig, Order } from "mercadopago";
import { prisma } from "@/lib/prisma";
import type { Producto } from "@/data/productos";

type Articulo = { producto: Producto; cantidad: number };
type Comprador = { email: string; first_name: string; last_name: string };

export async function prepararPago() {
  const webhook = process.env.MP_TEST_WEBHOOK_URL ?? "";
  const token = process.env.MP_ACCESS_TOKEN;
  if (real()) {
    if (!token || !process.env.MP_WEBHOOK_SECRET || !process.env.MP_SELLER_ID)
      throw new Error("Faltan credenciales");
    const retorno = tienda + "/api/mercadopago/confirmacion?retorno=";
    return crearCheckout(token, { success_url: retorno + "exito", pending_url: retorno + "pendiente", failure_url: retorno + "error" });
  }
  const db = new URL(process.env.DATABASE_URL ?? "");
  if (process.env.NODE_ENV !== "development" || !token || !process.env.MP_WEBHOOK_SECRET ||
      !["localhost", "127.0.0.1"].includes(db.hostname) || db.port !== "5433" ||
      db.pathname !== "/abuelito" ||
      !/^https:\/\/[a-z0-9-]+\.trycloudflare\.com\/api\/mercadopago\/webhook$/.test(webhook)) {
    throw new Error("Entorno de prueba incompleto");
  }
  const base = new URL(webhook).origin + "/pago/";
  const online = { success_url: base + "exito", pending_url: base + "pendiente", failure_url: base + "error" };
  // Comprueba el vendedor de la prueba acreditada antes de permitir un POST.
  const control = "ORDTST01M9F8XV1TTFVSNYW0QMGB651Y";
  const headers = { Authorization: "Bearer " + token };
  const [cuenta, prueba] = await Promise.all([
    fetch("https://api.mercadopago.com/users/me", { headers, cache: "no-store", signal: AbortSignal.timeout(10000) }),
    fetch("https://api.mercadopago.com/v1/orders/" + control, { headers, cache: "no-store", signal: AbortSignal.timeout(10000) }),
    ...Object.values(online).map(async url => {
      const res = await fetch(url, { cache: "no-store", redirect: "error", signal: AbortSignal.timeout(10000) });
      if (!res.ok || res.headers.get("x-abuelito") !== "prueba-v3") throw new Error("Revisa el túnel");
    }),
  ]);
  if (!cuenta.ok || !prueba.ok) throw new Error("Sin acceso a la prueba");
  const vendedor = await cuenta.json();
  const anterior = await prueba.json();
  if (!vendedor.id || anterior.id !== control || anterior.live_mode === true ||
      String(anterior.user_id) !== String(vendedor.id)) throw new Error("Vendedor inválido");

  return crearCheckout(token, online);
}

function crearCheckout(token: string, online: {success_url:string; pending_url:string; failure_url:string}) {
  const orders = new Order(new MercadoPagoConfig({ accessToken: token, options: { timeout: 15000 } }));
  return async (id: number, total: number, payer: Comprador, articulos: Articulo[]) => {
    const sufijo = (real() ? "&pedido=" : "/") + enlacePedido(id);
    const orden = await orders.create({
      requestOptions: { idempotencyKey: real() ? "abuelito-prod-" + id : "abuelito-local-test-pedido-" + id },
      body: {
        type: "online", processing_mode: "manual", external_reference: String(id),
        total_amount: total.toFixed(2), payer,
        config: { statement_descriptor: "ABUELITO", online: {
          success_url: online.success_url + sufijo,
          pending_url: online.pending_url + sufijo,
          failure_url: online.failure_url + sufijo,
          auto_return: "approved",
        } },
        items: articulos.map(({ producto, cantidad }) => ({
          title: producto.nombre, description: producto.descripcion, category_id: "others",
          external_code: String(producto.id), quantity: cantidad, unit_price: producto.precio.toFixed(2),
        })),
      },
    });
    if (!orden.id || !ordenValida(orden.id, "live_mode" in orden ? orden.live_mode : undefined) || orden.status !== "created" ||
        (real() && (!("user_id" in orden) || String(orden.user_id) !== process.env.MP_SELLER_ID)) ||
        orden.external_reference !== String(id) || orden.currency !== "MXN" ||
        Number(orden.total_amount) !== total || !orden.checkout_url) throw new Error("Orden inválida");
    const enlace = new URL(orden.checkout_url);
    if (enlace.origin !== "https://www.mercadopago.com.mx" || enlace.searchParams.get("order_id") !== orden.id)
      throw new Error("Enlace inesperado");
    const cambio = await prisma.pedido.updateMany({
      where: { id, total, estadoPago: "PENDIENTE", mpOrderId: null },
      data: { mpOrderId: orden.id },
    });
    if (cambio.count !== 1) throw new Error("Revisar pedido");
    console.info("Mercado Pago | pedido", id, "| Order ID", orden.id);
    return enlace.href;
  };
}
