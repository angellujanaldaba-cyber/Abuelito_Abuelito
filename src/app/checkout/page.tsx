import Checkout from "./Checkout";
import { modoPago } from "@/lib/mp-modo";

export const dynamic = "force-dynamic";

export default function CheckoutPage() {
  return <Checkout modo={modoPago()} />;
}
