// Server-side proxy: browser -> /v1/* (same origin) -> Render API.
// Forwards the caller credential to FastAPI, which checks tenant and scopes.
export const config = { maxDuration: 60 }; // covers a Render free cold start (~30-60 s)

const HOP = new Set(["host", "connection", "content-length", "x-api-key", "cookie", "authorization"]);
// Preview deployments can reach the same hosted API without a shared credential.
const HOSTED_API_URL = "https://kairos-api-s6nz.onrender.com";

export default {
  async fetch(req: Request): Promise<Response> {
    const credential = req.headers.get("authorization");
    if (!credential) return Response.json({ detail: "Sign in to access Kairos." }, { status: 401 });

    const url = new URL(req.url);
    const path = url.searchParams.get("p") ?? "";
    url.searchParams.delete("p");
    if (!path || path.split("/").some((part) => !/^[a-zA-Z0-9._~-]+$/.test(part) || part === "." || part === ".."))
      return Response.json({ detail: "Invalid API path." }, { status: 400 });
    const base = process.env.KAIROS_API_URL || HOSTED_API_URL;
    const qs = url.searchParams.toString();
    const target = `${base.replace(/\/$/, "")}/v1/${path}${qs ? `?${qs}` : ""}`;

    const headers = new Headers();
    req.headers.forEach((v, k) => { if (!HOP.has(k.toLowerCase())) headers.set(k, v); });
    headers.set("Authorization", credential);

    const hasBody = req.method !== "GET" && req.method !== "HEAD";
    const upstream = await fetch(target, {
      method: req.method,
      headers,
      body: hasBody ? await req.arrayBuffer() : undefined,
      redirect: "manual",
    });
    const out = new Headers(upstream.headers);
    out.delete("content-encoding");
    out.delete("content-length");
    out.set("Cache-Control", "private, no-store");
    return new Response(upstream.body, { status: upstream.status, headers: out });
  },
};
