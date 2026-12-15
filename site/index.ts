// Public Supabase Edge Function: proxies chat requests to Anthropic.
// The key lives in the ANTHROPIC_API_KEY secret, never in the browser or the repo.
// Deploy with:  supabase functions deploy chat --no-verify-jwt

const MODEL = "claude-sonnet-5-5";
const SYSTEM = "You are Aven, a friendly, concise assistant.";
const MAX_TOKENS = 600;          // cap reply size (cost control)
const MAX_MESSAGES = 20;         // cap conversation length sent per request
const MAX_CHARS = 2000;          // cap each message
const RATE_LIMIT = 15;           // requests per IP per window
const WINDOW_MS = 60_000;

// Optional: lock to your site, e.g. ALLOWED_ORIGIN=https://yourname.github.io
const ALLOWED_ORIGIN = Deno.env.get("ALLOWED_ORIGIN") ?? "*";

const corsHeaders = {
  "Access-Control-Allow-Origin": ALLOWED_ORIGIN,
  "Access-Control-Allow-Headers": "content-type",
  "Access-Control-Allow-Methods": "POST, OPTIONS",
};

const json = (body: unknown, status = 200) =>
  new Response(JSON.stringify(body), {
    status,
    headers: { ...corsHeaders, "Content-Type": "application/json" },
  });

// Best-effort in-memory rate limiter (resets when the instance recycles).
const hits = new Map<string, number[]>();
function limited(ip: string): boolean {
  const now = Date.now();
  const recent = (hits.get(ip) ?? []).filter((t) => now - t < WINDOW_MS);
  recent.push(now);
  hits.set(ip, recent);
  if (hits.size > 5000) hits.clear();
  return recent.length > RATE_LIMIT;
}

Deno.serve(async (req) => {
  if (req.method === "OPTIONS") return new Response("ok", { headers: corsHeaders });
  if (req.method !== "POST") return json({ error: "Method not allowed" }, 405);

  // Block other websites from using the function (browsers send Origin).
  const origin = req.headers.get("origin");
  if (ALLOWED_ORIGIN !== "*" && origin !== ALLOWED_ORIGIN) {
    return json({ error: "Origin not allowed." }, 403);
  }

  const ip = (req.headers.get("x-forwarded-for") ?? "unknown").split(",")[0].trim();
  if (limited(ip)) return json({ error: "Too many messages, slow down a little." }, 429);

  const apiKey = Deno.env.get("ANTHROPIC_API_KEY");
  if (!apiKey) return json({ error: "Server is missing ANTHROPIC_API_KEY." }, 500);

  let payload: any;
  try { payload = await req.json(); } catch { return json({ error: "Invalid JSON" }, 400); }

  // Validate and clamp messages; the client controls nothing else (model, system, tokens are fixed here).
  const messages = (Array.isArray(payload.messages) ? payload.messages : [])
    .filter((m: any) => (m?.role === "user" || m?.role === "assistant") && typeof m?.content === "string")
    .slice(-MAX_MESSAGES)
    .map((m: any) => ({ role: m.role, content: m.content.slice(0, MAX_CHARS) }));
  if (!messages.length || messages[messages.length - 1].role !== "user") {
    return json({ error: "No message to answer." }, 400);
  }

  const res = await fetch("https://api.anthropic.com/v1/messages", {
    method: "POST",
    headers: {
      "content-type": "application/json",
      "x-api-key": apiKey,
      "anthropic-version": "2023-06-01",
    },
    body: JSON.stringify({ model: MODEL, max_tokens: MAX_TOKENS, system: SYSTEM, messages }),
  });

  const data = await res.json().catch(() => ({}));
  if (!res.ok) return json({ error: data?.error?.message || `AI error (${res.status})` }, 502);

  const reply = (data.content ?? [])
    .filter((b: any) => b.type === "text")
    .map((b: any) => b.text)
    .join("\n")
    .trim();
  return json({ reply: reply || "(empty response)" });
});
