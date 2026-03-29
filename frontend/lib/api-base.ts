/** Browser API base URL: localStorage overrides build-time env (client only). */

const LS_BASE = "apex_api_base";

export function getApiBase(): string {
  if (typeof window !== "undefined") {
    const s = window.localStorage.getItem(LS_BASE)?.trim();
    if (s) return s.replace(/\/$/, "");
  }
  return process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
}

export function setStoredApiBase(url: string | null): void {
  if (typeof window === "undefined") return;
  if (url == null || url.trim() === "") {
    window.localStorage.removeItem(LS_BASE);
  } else {
    window.localStorage.setItem(LS_BASE, url.trim().replace(/\/$/, ""));
  }
}
