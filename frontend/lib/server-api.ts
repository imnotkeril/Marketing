export function serverApiBase(): string {
  return process.env.INTERNAL_API_URL || process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
}

export async function serverApiGet<T>(path: string): Promise<T> {
  const key = process.env.APEX_API_KEY;
  const headers: Record<string, string> = {};
  if (key) headers["X-API-Key"] = key;
  const r = await fetch(`${serverApiBase()}${path}`, { headers, cache: "no-store" });
  if (!r.ok) throw new Error(await r.text());
  return r.json() as Promise<T>;
}
