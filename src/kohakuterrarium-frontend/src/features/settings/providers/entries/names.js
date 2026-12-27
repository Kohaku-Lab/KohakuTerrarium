import { providerName } from "@/features/models/inventory/providerName"

const SUBSCRIPTIONS = {
  codex: "providers.name.codex",
  "grok-subscription": "providers.name.grok",
}
const PROGRAMS = { "claude-code": "Claude Code", agy: "Google Antigravity (agy)" }

/** What people call the provider `backend`, in the words of `t`. */
export function nameOf(backend, t) {
  const { name, built_in: builtIn, title } = backend
  if (builtIn !== false && SUBSCRIPTIONS[name]) return t(SUBSCRIPTIONS[name])
  return PROGRAMS[name] || providerName(name, builtIn !== false, title)
}
