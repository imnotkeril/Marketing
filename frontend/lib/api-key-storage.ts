const LS_KEY = "apex_api_key";

export function getStoredApexApiKey(): string | null {
  if (typeof window === "undefined") return null;
  const v = window.localStorage.getItem(LS_KEY)?.trim();
  return v || null;
}

export function setStoredApexApiKey(key: string | null): void {
  if (typeof window === "undefined") return;
  if (key == null || key === "") {
    window.localStorage.removeItem(LS_KEY);
  } else {
    window.localStorage.setItem(LS_KEY, key);
  }
}
