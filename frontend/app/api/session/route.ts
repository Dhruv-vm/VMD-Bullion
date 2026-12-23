export const dynamic = "force-dynamic";

/** Gives an open page a new pass after its old one ran out. The cookie is set in proxy.ts. */
export async function POST() {
  return new Response(null, { status: 204, headers: { "Cache-Control": "no-store" } });
}
