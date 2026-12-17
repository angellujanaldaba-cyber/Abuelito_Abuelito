export type EstadoPagoOrden =
  | "PENDIENTE"
  | "PROCESANDO"
  | "REQUIERE_ACCION"
  | "PAGADO"
  | "RECHAZADO"
  | "CANCELADO"
  | "REEMBOLSO_PARCIAL"
  | "REEMBOLSADO"
  | "CONTRACARGO";

type PedidoEsperado = { id: number; total: number; mpOrderId: string };

export function obtenerEstadoPago(orden: any, pedido: PedidoEsperado): EstadoPagoOrden | null {
  if (
    !orden ||
    String(orden.id).toUpperCase() !== pedido.mpOrderId ||
    orden.external_reference !== String(pedido.id) ||
    orden.currency !== "MXN" ||
    Number(orden.total_amount) !== pedido.total ||
    pedido.total <= 0
  ) return null;

  switch (`${orden.status}:${orden.status_detail}`) {
    case "created:created":
      return "PENDIENTE";
    case "processing:in_process":
    case "processing:pending_review_manual":
      return "PROCESANDO";
    case "action_required:waiting_capture":
    case "action_required:pending_challenge":
      return "REQUIERE_ACCION";
    case "processed:accredited":
      return Number(orden.total_paid_amount) === pedido.total ? "PAGADO" : null;
    case "processed:partially_refunded":
      return "REEMBOLSO_PARCIAL";
    case "failed:bad_filled_card_data":
    case "failed:invalid_card_token":
    case "failed:high_risk":
    case "failed:rejected_by_issuer":
    case "failed:required_call_for_authorize":
    case "failed:max_attempts_exceeded":
    case "failed:card_disabled":
    case "failed:insufficient_amount":
    case "failed:amount_limit_exceeded":
    case "failed:invalid_installments":
    case "failed:processing_error":
    case "failed:failed":
      return "RECHAZADO";
    case "canceled:canceled":
    case "canceled:expired":
      return "CANCELADO";
    case "refunded:refunded":
      return "REEMBOLSADO";
    case "charged_back:in_process":
    case "charged_back:settled":
    case "charged_back:reimbursed":
      return "CONTRACARGO";
    default:
      return null;
  }
}
