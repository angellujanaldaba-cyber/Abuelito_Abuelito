import { real, modoPago, tienda } from "@/lib/mp-modo";
import { prepararPago } from "@/lib/mp-prueba";
import type { Prisma } from "@prisma/client";
import { NextResponse } from "next/server";
import { productos } from "@/data/productos";
import { prisma } from "@/lib/prisma";

export async function POST(req: Request) {
  try {
    const data = await req.json().catch(() => null);
    const { nombre, telefono, direccion, comentarios, carrito } = data ?? {};
    if (
      ![nombre, telefono, direccion].every(
        (campo) => typeof campo === "string" && campo.trim().length > 0
      ) ||
      (comentarios != null && typeof comentarios !== "string") ||
      !Array.isArray(carrito) || carrito.length === 0
    ) {
      return NextResponse.json({ error: "Datos incompletos" }, { status: 400 });
    }

    const pago = modoPago();
    if ((data.pago ?? null) !== pago) return NextResponse.json({error:"Actualiza la página para continuar."}, {status:409});
    const email = typeof data.email === "string" ? data.email.trim() : "";
    const apellido = typeof data.apellido === "string" ? data.apellido.trim() : "";
    const comprador = real()
      ? email.length <= 254 && /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email) && !/@testuser\.com$/i.test(email)
      : /^test_user_\d+@testuser\.com$/i.test(email);
    if (pago && (req.headers.get("origin") !== (real() ? tienda : "http://localhost:3000") ||
        !comprador || !apellido || apellido.length > 50 || nombre.trim().length > 50)) {
      return NextResponse.json({error:"Revisa el nombre, los apellidos y el correo del comprador."}, {status:400});
    }
    const articulos: { producto: (typeof productos)[number]; cantidad: number }[] = [];
    let total = 0;
    const items: Prisma.PedidoItemCreateWithoutPedidoInput[] = [];
    for (const item of carrito) {
      const producto = productos.find((p) => p.id === item?.id);
      const cantidad = item?.cantidad;
      if (!producto || !Number.isSafeInteger(cantidad) || cantidad < 1) {
        return NextResponse.json({ error: "Carrito inválido" }, { status: 400 });
      }

      total += producto.precio * cantidad;
      if (total > 2147483647) {
        return NextResponse.json({ error: "Total fuera de rango" }, { status: 400 });
      }

      articulos.push({ producto, cantidad });
      items.push({
        nombre: producto.nombre,
        precio: producto.precio,
        cantidad,
        imagenurl: producto.imagenUrl,
      });
    }

    const cobrar = pago ? await prepararPago().catch(() => null) : null;
    if (pago && !cobrar) {
      return NextResponse.json({ error: "El pago no está disponible. No se creó el pedido." }, { status: 503 });
    }
    const pedido = await prisma.pedido.create({
      data: {
        nombre: pago ? nombre.trim() + " " + apellido : nombre,
        telefono,
        direccion,
        comentarios,
        total,
        estadoPago: "PENDIENTE",
        items: { create: items },
      },
      select: { id: true },
    });

    if (cobrar) {
      try {
        const checkout = await cobrar(pedido.id, total, {
          email, first_name: nombre.trim(), last_name: apellido,
        }, articulos);
        return NextResponse.json({ id: pedido.id, checkout }, { status: 201 });
      } catch {
        console.error("Revisar orden del pedido", pedido.id);
        return NextResponse.json({ id: pedido.id, error: `Pedido #${pedido.id} pendiente. Revisa la orden antes de reintentar.` }, { status: 502 });
      }
    }
    return NextResponse.json(pedido, { status: 201 });
  } catch (error) {
    console.error("Error creando pedido", error);
    return NextResponse.json({ error: "Error creando pedido" }, { status: 500 });
  }
}
