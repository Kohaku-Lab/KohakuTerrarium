import { providerName } from "@/features/models/inventory/providerName"

const SUBSCRIPTIONS = {
  codex: "providers.name.codex",
  "grok-subscription": "providers.name.grok",
}
// As the companies are called in the list of what can be connected.
const COMPANIES = {
  qwen: "Qwen",
  gemini: "Google Gemini",
  mimo: "Xiaomi MiMo",
  "glm-coding": "GLM Coding Plan",
}
const PROGRAMS = { "claude-code": "Claude Code", agy: "Google Antigravity (agy)" }

/** What people call the provider `backend`, in the words of `t`. */
export function nameOf(backend, t) {
  const { name, built_in: builtIn, title } = backend
  if (builtIn !== false && SUBSCRIPTIONS[name]) return t(SUBSCRIPTIONS[name])
  if (builtIn !== false && COMPANIES[name]) return COMPANIES[name]
  return PROGRAMS[name] || providerName(name, builtIn !== false, title)
}
