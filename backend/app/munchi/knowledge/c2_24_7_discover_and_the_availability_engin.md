# 24/7 Discover and the availability engine

What the student sees ( /discover ): the whole catalogue with filters for meal slot, diet, price, cuisine, "open now", protein and deals.

Filters live in the URL, so a filtered view can be shared or bookmarked.

How "open now" works: the availability engine reads each restaurant's schedule rows and decides open/closed for the current (or simulated) time. It handles overnight windows (e.g. 8 pm–3 am, which crosses midnight) and four meal slots: breakfast, lunch, evening & dinner, late night.

Every result carries its data source so the screen can label it as demo data; it never claims real-time availability.

Where: frontend/src/app/(app)/discover/ · backend/app/api/food_discovery.py · services/availability_engine.py · services/catalogue.py · tables restaurants , restaurant_schedules , food_items
