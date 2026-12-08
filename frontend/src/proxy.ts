import { NextResponse } from "next/server";
import type { NextRequest } from "next/server";

/**
 * Fast route guard. It only checks that a session cookie exists; the backend still
 * verifies the JWT (signature, expiry, token_version) on every API call, and the client
 * redirects to /login on any 401. Never trust this check alone for authorisation.
 */
const COOKIE = "fv_session";
const PUBLIC = ["/login", "/signup"];

export function proxy(request: NextRequest) {
  const { pathname, search } = request.nextUrl;
  const hasSession = Boolean(request.cookies.get(COOKIE)?.value);
  const isPublic = PUBLIC.some((p) => pathname === p || pathname.startsWith(`${p}/`));

  if (!hasSession && !isPublic) {
    const url = new URL("/login", request.url);
    if (pathname !== "/") url.searchParams.set("next", pathname + search);
    return NextResponse.redirect(url);
  }
  // Signed-in users on /login are redirected client-side after /api/auth/me confirms the
  // session. Redirecting here on cookie presence alone would loop on an expired cookie.
  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!api|_next/static|_next/image|favicon.ico|.*\\.(?:png|jpg|jpeg|svg|webp|ico)$).*)"],
};
