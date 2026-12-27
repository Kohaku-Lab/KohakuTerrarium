import { nameIn } from "@/features/models/inventory/companies"
import { useLocaleStore } from "@/platform/i18n/locale"

const KNOWN = {
  codex: "ChatGPT",
  "grok-subscription": "Grok",
  deepseek: "DeepSeek",
  qwen: "Qwen",
  "opencode-go": "OpenCode Go",
  minimax: "MiniMax",
  groq: "Groq",
  openai: "OpenAI",
  openrouter: "OpenRouter",
  anthropic: "Anthropic",
  gemini: "Google Gemini",
  mimo: "Xiaomi MiMo",
  "kimi-code": "Kimi Code",
  "glm-coding": "GLM Coding Plan",
}

/**
 * What a provider is called on the screen: one of a package by the `title` the package gives it,
 * a built-in one by its brand, both as they are called in the language of the page; any other by
 * its own name.
 */
export function providerName(name, builtIn = true, title = "") {
  const brand = title || (builtIn && KNOWN[name])
  return brand ? nameIn(useLocaleStore().locale, name, brand) : name
}

const SIGN_IN = new Set(["codex", "grok-subscription"])

/** Whether a provider is used by signing in and not with a key. */
export const signsIn = (backend) => SIGN_IN.has(backend?.backend_type) && !backend.base_url
