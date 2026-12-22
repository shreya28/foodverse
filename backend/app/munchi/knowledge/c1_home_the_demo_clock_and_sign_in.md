# Home, the demo clock and sign-in

Home ( / ) shows time-aware picks (breakfast in the morning, late-night food after 11 pm), the Crave AI ask box, any budget alert from Pocket, and collections.

The demo clock is a pill in the header that simulates any time of day, such as 23:45. It is stored in the browser ( localStorage["fv-demo-clock"] ) and sent to the API as at=HH:MM . Every availability decision uses it, which is how the "11:45 PM" demo works at any real time.

Sign-in: email and password (Argon2-hashed), or one-click Try the demo ( POST /api/auth/demo ), enabled only when DEMO_LOGIN_ENABLED=true . The demo password is never sent to the browser and cannot be changed.

Where: frontend/src/app/(app)/page.tsx · frontend/src/app/(auth)/ · backend/app/api/auth.py
