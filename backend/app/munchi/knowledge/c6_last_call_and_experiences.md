# Last Call and Experiences

Last Call ( /last-call )

Discounted end-of-day food that restaurants would otherwise waste, available for a limited time before closing. Students reserve a pickup (simulated).

A pipeline runs every few minutes ( last_call.expiry ) to expire old listings, and students who saved a dish can be notified when a Last Call listing for it is about to expire.

Stock is held while a test payment is pending. The Last Call agent brings matching deals into agent answers.

Experiences ( /experiences )

Group food outings such as tasting trails. Students can book them (simulated: no restaurant is contacted). The per-person share is logged to Pocket.

The Experience Planning agent suggests them when a request mentions a group.

Where: backend/app/api/last_call.py , experiences.py · tables surplus_listings , surplus_reservations , experiences , experience_bookings
