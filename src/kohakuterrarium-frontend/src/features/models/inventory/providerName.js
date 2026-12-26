const KNOWN = {
  codex: "Codex",
  "grok-subscription": "Grok",
  deepseek: "DeepSeek",
  qwen: "Qwen · DashScope",
  "opencode-go": "OpenCode Go",
  minimax: "MiniMax",
  groq: "Groq",
  openai: "OpenAI",
  openrouter: "OpenRouter",
  anthropic: "Anthropic",
  gemini: "Gemini",
  mimo: "MiMo",
  "kimi-code": "Kimi Code",
  "glm-coding": "GLM Coding",
}

/**
 * What a provider is called on the screen: one of a package by the `title` the package gives it,
 * a built-in one by its brand, any other by its own name.
 */
export const providerName = (name, builtIn = true, title = "") =>
  title || (builtIn && KNOWN[name]) || name

const SIGN_IN = new Set(["codex", "grok-subscription"])

/** Whether a provider is used by signing in and not with a key. */
export const signsIn = (backend) => SIGN_IN.has(backend?.backend_type) && !backend.base_url
