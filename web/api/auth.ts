// Server-side proxy: browser -> /neon-auth/* (same origin, so the session cookie is first-party) -> Neon Auth.
// A plain Vercel rewrite cannot do this: it adds X-Forwarded-Host, which Neon rejects (INVALID_HOSTNAME).
export const config = { maxDuration: 30 };

const DEFAULT_URL = "https://ep-winter-haze-ber53nvu.neonauth.c-9.us-east-2.aws.neon.tech/neondb/auth";
// Only what Neon Auth needs. x-forwarded-for keeps its rate limits per visitor.
const FORWARD = ["accept", "content-type", "cookie", "origin", "referer", "user-agent", "x-forwarded-for"];

export default {
  async fetch(req: Request): Promise<Response> {
    const url = new URL(req.url);
    const path = url.searchParams.get("p") ?? "";
    url.searchParams.delete("p");
    if (path.includes("..")) return Response.json({ message: "bad path" }, { status: 400 });
    const qs = url.searchParams.toString();
    const base = (process.env.KAIROS_NEON_AUTH_URL ?? DEFAULT_URL).replace(/\/$/, "");

    const headers = new Headers();
    req.headers.forEach((v, k) => {
      const name = k.toLowerCase();
      if (FORWARD.includes(name) || name.startsWith("x-neon-")) headers.set(name, v);
    });

    const hasBody = req.method !== "GET" && req.method !== "HEAD";
    const upstream = await fetch(`${base}/${path}${qs ? `?${qs}` : ""}`, {
      method: req.method,
      headers,
      body: hasBody ? await req.arrayBuffer() : undefined,
      redirect: "manual",
    });
    const out = new Headers(upstream.headers);
    out.delete("content-encoding");
    out.delete("content-length");
    return new Response(upstream.body, { status: upstream.status, headers: out });
  },
};
