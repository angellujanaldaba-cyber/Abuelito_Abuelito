"use client";

import { useState, useRef, FormEvent } from "react";
import { useCarrito } from "@/store/carrito";
import { useRouter } from "next/navigation";

export default function Checkout({ modo }: { modo: "mp" | "mp-prueba" | null }) {
  const prueba = modo === "mp-prueba";
  const ocupado = useRef(false);
  const [form, setForm] = useState({
    nombre: "",
    apellido: "",
    email: "",
    telefono: "",
    direccion: "",
    comentarios: "",
  });


  const [error, setError] = useState<string | null>(null);
  const [enviando, setEnviando] = useState(false);

  const carrito = useCarrito((state) => state.items);
  const vaciar = useCarrito((state) => state.vaciar);

  const total = carrito.reduce(
    (acc, item) => acc + item.precio * item.cantidad,
    0
  );

  const router = useRouter();

  // ==============================
  //      HANDLE SUBMIT
  // ==============================
  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    if (ocupado.current || !carrito.length) return;
    ocupado.current = true;
    setEnviando(true);
    setError(null);

    try {
      const res = await fetch("/api/pedidos", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          ...form,
          pago: modo,
          carrito,
        }),
      });

      const respuesta = await res.json();
      if (!res.ok) {
        setError(respuesta.error || "No se pudo crear el pedido.");
        if (!respuesta.id) {
          ocupado.current = false;
          setEnviando(false);
        }
        return;
      }
      if (modo) {
        if (!respuesta.checkout) throw new Error("Falta el enlace");
        window.location.assign(respuesta.checkout);
        return;
      }
      vaciar();
      router.push(`/pedido-exito?id=${respuesta.id}`);
    } catch {
      setError("Se perdió la respuesta. Verifica si ya existe el pedido antes de repetir la compra.");
    }
  };

  // ==============================
  //       RENDER DEL COMPONENTE
  // ==============================
  return (
    <main className="min-h-screen p-10">
      <h1 className="text-4xl font-bold mb-6">Finalizar pedido</h1>

      <form onSubmit={handleSubmit} className="max-w-xl space-y-4">
        <input
          className="w-full border p-2 rounded"
          required maxLength={modo ? 50 : undefined}
          placeholder={modo ? "Nombre(s)" : "Nombre completo"}
          value={form.nombre}
          onChange={(e) =>
            setForm({ ...form, nombre: e.target.value })
          }
        />

        {modo && <>
          <input required maxLength={50} placeholder="Apellidos" className="w-full border p-2 rounded"
            value={form.apellido} onChange={e => setForm({ ...form, apellido: e.target.value })} />
          <input required type="email" placeholder={prueba ? "Correo del comprador de prueba" : "Correo electrónico"} className="w-full border p-2 rounded"
            value={form.email} onChange={e => setForm({ ...form, email: e.target.value })} />
          <p className="text-amber-800">{prueba ? "Modo de prueba. Usa datos ficticios y tarjeta de prueba." : "Continuarás a Mercado Pago para realizar un pago real."}</p>
        </>}
        <input required
          className="w-full border p-2 rounded"
          placeholder="Teléfono"
          value={form.telefono}
          onChange={(e) =>
            setForm({ ...form, telefono: e.target.value })
          }
        />

        <input
          className="w-full border p-2 rounded"
          required placeholder="Dirección"
          value={form.direccion}
          onChange={(e) =>
            setForm({ ...form, direccion: e.target.value })
          }
        />

        <textarea
          className="w-full border p-2 rounded"
          placeholder="Comentarios"
          value={form.comentarios}
          onChange={(e) =>
            setForm({ ...form, comentarios: e.target.value })
          }
        />

        {error && (
          <p className="p-3 bg-red-200 text-red-800 rounded">{error}</p>
        )}

        <p className="font-bold">Total ${total} MXN</p>
        <button
          type="submit"
          disabled={enviando || !carrito.length}
          className="bg-emerald-600 text-white px-4 py-2 rounded"
        >
          {enviando ? "Procesando…" : prueba ? "Pagar con Mercado Pago (prueba)" : modo ? "Pagar con Mercado Pago" : "Confirmar pedido"}
        </button>
      </form>
    </main>
  );
}
