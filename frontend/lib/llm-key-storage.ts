const PREFIX = "apex_llm_";

export type LlmProviderSlot = "openai" | "anthropic" | "perplexity" | "xai";

export function getStoredLlmKey(slot: LlmProviderSlot): string | null {
  if (typeof window === "undefined") return null;
  const v = window.localStorage.getItem(PREFIX + slot)?.trim();
  return v || null;
}

export function setStoredLlmKey(slot: LlmProviderSlot, value: string | null): void {
  if (typeof window === "undefined") return;
  const k = PREFIX + slot;
  if (value == null || value.trim() === "") {
    window.localStorage.removeItem(k);
  } else {
    window.localStorage.setItem(k, value.trim());
  }
}

/** Header names must match backend request_llm_context.HEADER_MAP */
export const CLIENT_LLM_HEADER: Record<LlmProviderSlot, string> = {
  openai: "X-Client-OpenAI-Key",
  anthropic: "X-Client-Anthropic-Key",
  perplexity: "X-Client-Perplexity-Key",
  xai: "X-Client-XAI-Key",
};
