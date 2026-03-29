/** Parse FastAPI / generic JSON errors for UI */

export async function readApiError(response: Response): Promise<string> {
  const text = await response.text();
  if (!text) return response.statusText || `HTTP ${response.status}`;
  try {
    const j = JSON.parse(text) as { detail?: unknown };
    if (j.detail == null) return text;
    if (typeof j.detail === "string") return j.detail;
    if (Array.isArray(j.detail)) {
      return j.detail
        .map((x: { msg?: string; loc?: unknown }) => x.msg || JSON.stringify(x))
        .join("; ");
    }
    return JSON.stringify(j.detail);
  } catch {
    return text;
  }
}
