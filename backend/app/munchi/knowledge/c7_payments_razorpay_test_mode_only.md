# Payments (Razorpay, test mode only)

Experience bookings and Last Call reservations can go through Razorpay Standard Checkout in test mode . No real money ever moves; live keys

( rzp_live_… ) are refused in code because every listing is demo data. Without keys, both flows simply confirm instantly.

The API creates the booking as pending_payment and a Razorpay order (amount in paise). An unpaid Last Call reservation holds stock for a few minutes.

The browser opens Razorpay Checkout with that order id.

POST /api/payments/verify checks the signature, HMAC-SHA256(order_id|payment_id, key secret) , before confirming. Closing Checkout cancels and releases the hold.

An optional webhook ( payment.captured , order.paid ), authenticated by Razorpay's signature header, confirms payments whose tab closed early. Fulfilment is idempotent, so a double confirmation is harmless.

Pocket logs the spend only after payment. The secret key never reaches the browser.

The production deployment has no Razorpay keys set, so on the live site bookings confirm instantly without a checkout step.

Where: backend/app/integrations/razorpay.py · backend/app/api/payments.py · table payments
