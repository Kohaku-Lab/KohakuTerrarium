/** What helps when a tool, an MCP server, a search or an install was refused. */

import { ON_THE_WAY, refusalInResult, refusalReason, refusalTitle } from "./refusal.js"

const WORDS = "chat.refusedTool."
const MCP = " (MCP)"
// The names of the services tools use, and what the settings call them.
const PROVIDERS = {
  ChatGPT: "codex",
  Grok: "grok-subscription",
  DeepSeek: "deepseek",
  OpenAI: "openai",
}
const CHOICE = ["web_search", "web_fetch"]
const IN_SETTINGS = ["no_key", "key", "no_sign_in", "sign_in", "expired"]
const SAME_HELP = { expired: "sign_in", busy: "wait", away: "wait", empty: "blocked" }
const HELPED = [
  ...IN_SETTINGS,
  ...ON_THE_WAY,
  ...["credit", "limit", "model", "content", "size", "gone", "blocked", "repository"],
]
const MCP_HELP = {
  program: "mcpCommand",
  ended: "mcpCommand",
  starting: "mcpStarting",
  no_server: "mcpAddress",
  unreached: "mcpAddress",
  away: "mcpAddress",
  denied: "mcpSignIn",
  busy: "wait",
}

const isServer = ({ service }) => !!service?.endsWith(MCP)
const isChosen = ({ service }) => service in PROVIDERS || service === "DuckDuckGo"

/** What the user can do about it, in one or two sentences; "" when nothing is known. */
export function toolHelp(t, refusal, { tool = "", mayChange = true } = {}) {
  const { kind } = refusal
  const place = toolSettings(refusal)
  if ((place || ON_THE_WAY.includes(kind)) && !mayChange) return t(`${WORDS}askHost`)
  if (isServer(refusal)) {
    const helps = MCP_HELP[kind] || (ON_THE_WAY.includes(kind) && kind)
    return helps ? t(WORDS + helps) : ""
  }
  const help = SAME_HELP[kind] || (HELPED.includes(kind) ? kind : "")
  if (!help || (IN_SETTINGS.includes(kind) && !place)) return ""
  const sentences = [t(WORDS + help)]
  if (CHOICE.includes(tool) && isChosen(refusal)) sentences.push(t(`${WORDS}choose`, { tool }))
  return sentences.reduce((said, more) => said + (/[。？！]$/.test(said) ? "" : " ") + more)
}

/** The section of the settings, and the place in it, that helps; null for none. */
export function toolSettings(refusal) {
  const { kind, service } = refusal
  if (isServer(refusal)) return MCP_HELP[kind] && kind !== "busy" ? { section: "mcp" } : null
  if (!IN_SETTINGS.includes(kind) || !PROVIDERS[service]) return null
  return { section: "providers", anchor: `provider:${PROVIDERS[service]}` }
}

/** The lines after the refusal that the user needs: how to give an unknown key, what an MCP server answered. */
export function linesBehind({ refusal, rest }) {
  if (isServer(refusal)) return !refusal.said || !rest.includes(refusal.said) ? rest : ""
  return refusal.kind === "no_key" && !PROVIDERS[refusal.service] ? rest : ""
}

/** What became of the update of a package, with a refusal in it in the language of `t`. */
export function saidOfUpdate(t, message) {
  const [, name, error] = /^Failed to update ([^:]+): ([^]*)$/.exec(message) || []
  const said = error && saidOfService(t, error)
  return said ? `${name}: ${said}` : message
}

/** The whole error of a service in the language of `t`, a line each; "" when it is no refusal. With `help: false` in `options` it does not say what to do. */
export function saidOfService(t, error, options) {
  const found = refusalInResult(error)
  if (!found) return ""
  const { refusal } = found
  return [
    refusalTitle(t, refusal),
    options?.help === false ? "" : toolHelp(t, refusal, options),
    refusalReason(t, refusal),
    linesBehind(found),
  ]
    .filter(Boolean)
    .join("\n")
}
