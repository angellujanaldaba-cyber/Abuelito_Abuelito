import { modoPago } from "./mp-modo";
import { createHmac, timingSafeEqual } from "node:crypto";

function firma(datos: string) {
  const secret = process.env.MP_WEBHOOK_SECRET;
  if (!secret || !modoPago()) throw new Error("Pagos inactivos");
  return createHmac("sha256", secret).update("abuelito:retorno:v1:" + datos).digest("hex");
}

export function enlacePedido(id: number) {
  const datos = id + "." + (Date.now() + 86400000);
  return datos + "." + firma(datos);
}

export function verificarEnlace(valor: string) {
  if (!/^[1-9]\d{0,9}\.\d{13}\.[a-f0-9]{64}$/.test(valor)) return null;
  const [id, vence, mac] = valor.split(".");
  if (Number(vence) <= Date.now() || Number(id) > 2147483647) return null;
  return timingSafeEqual(Buffer.from(mac), Buffer.from(firma(id + "." + vence))) ? Number(id) : null;
}
