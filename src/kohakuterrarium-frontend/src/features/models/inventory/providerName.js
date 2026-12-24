const KNOWN = {
  codex: "Codex",
  "grok-subscription": "Grok",
  deepseek: "DeepSeek",
  qwen: "Qwen · DashScope",
  "opencode-go": "OpenCode Go",
  minimax: "MiniMax",
  openai: "OpenAI",
  openrouter: "OpenRouter",
  anthropic: "Anthropic",
  gemini: "Gemini",
  mimo: "MiMo",
  "kimi-code": "Kimi Code",
  "glm-coding": "GLM Coding",
}

/** What a provider is called on the screen: a built-in one by its brand, any other by its own name. */
export const providerName = (name, builtIn = true) => (builtIn && KNOWN[name]) || name

const SIGN_IN = new Set(["codex", "grok-subscription"])

/** Whether a provider is used by signing in and not with a key. */
export const signsIn = (backend) => SIGN_IN.has(backend?.backend_type) && !backend.base_url
