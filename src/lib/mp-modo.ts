export const tienda = "https://dev.miguelinfra.com";

export function real() {
  return process.env.NODE_ENV === "production" && process.env.MP_MODE === "production";
}

export function modoPago() {
  if (real()) return "mp";
  if (process.env.NODE_ENV === "development" && process.env.NEXT_PUBLIC_MP_PRUEBA === "1") return "mp-prueba";
  return null;
}

export function ordenValida(id: string, live: unknown) {
  if (real()) return /^ORD(?!TST)[A-Z0-9]+$/.test(id) && (live === true || live === undefined);
  return modoPago() === "mp-prueba" && /^ORDTST[A-Z0-9]+$/.test(id) && live !== true;
}
