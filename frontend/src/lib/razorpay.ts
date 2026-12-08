import { api } from "@/lib/api";

/** What the API returns when a booking or reservation needs a (test mode) Razorpay payment. */
export type Checkout = {
  provider: "razorpay";
  mode: "test";
  key_id: string;
  order_id: string;
  amount: number; // paise
  currency: "INR";
  name: string;
  description: string;
};

export type PayResult = { status: "confirmed"; message: string } | { status: "dismissed" };

type RazorpayResponse = { razorpay_payment_id: string; razorpay_order_id: string; razorpay_signature: string };
type RazorpayInstance = { open: () => void; on: (event: "payment.failed", cb: () => void) => void };
type RazorpayCtor = new (options: Record<string, unknown>) => RazorpayInstance;

const SCRIPT = "https://checkout.razorpay.com/v1/checkout.js";
let loading: Promise<RazorpayCtor> | null = null;

function loadCheckout(): Promise<RazorpayCtor> {
  const w = window as unknown as { Razorpay?: RazorpayCtor };
  if (w.Razorpay) return Promise.resolve(w.Razorpay);
  loading ??= new Promise<RazorpayCtor>((resolve, reject) => {
    const s = document.createElement("script");
    s.src = SCRIPT;
    s.async = true;
    s.onload = () => (w.Razorpay ? resolve(w.Razorpay) : reject(new Error("Razorpay Checkout did not load.")));
    s.onerror = () => {
      loading = null;
      reject(new Error("Couldn't load Razorpay Checkout. Check your connection and try again."));
    };
    document.body.appendChild(s);
  });
  return loading;
}

/**
 * Open Razorpay Checkout for a server-created order. The payment counts only after the server
 * verifies Razorpay's signature; closing the checkout releases the pending booking or reservation.
 */
export async function payWithRazorpay(c: Checkout): Promise<PayResult> {
  const Razorpay = await loadCheckout();
  return new Promise<PayResult>((resolve, reject) => {
    let settled = false;
    const rzp = new Razorpay({
      key: c.key_id,
      amount: c.amount,
      currency: c.currency,
      name: c.name,
      description: c.description,
      order_id: c.order_id,
      theme: { color: "#FC8019" },
      handler: (r: RazorpayResponse) => {
        settled = true;
        api
          .post<{ status: "confirmed" | "needs_refund"; message: string }>("/api/payments/verify", r)
          .then((v) => (v.status === "confirmed" ? resolve({ status: "confirmed", message: v.message }) : reject(new Error(v.message))))
          .catch(reject);
      },
      modal: {
        ondismiss: () => {
          if (settled) return;
          settled = true;
          api
            .post(`/api/payments/${encodeURIComponent(c.order_id)}/cancel`)
            .catch(() => undefined)
            .finally(() => resolve({ status: "dismissed" }));
        },
      },
    });
    // Failed attempts stay inside Checkout so the student can retry; closing it releases the hold.
    rzp.on("payment.failed", () => undefined);
    rzp.open();
  });
}
