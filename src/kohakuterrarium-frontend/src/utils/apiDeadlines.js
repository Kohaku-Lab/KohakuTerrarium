/**
 * Client deadlines for requests the server may legitimately take longer than
 * the 30 s default to answer. Each value outlasts the server-side bound it
 * names, so the server's own answer or error arrives before the client gives up.
 */

// Added to a server-side bound so the server's answer arrives first.
export const SERVER_BOUND_MARGIN_MS = 15000

// Whole-log or whole-directory reads and a few sequential upstream fetches.
export const SLOW_READ_TIMEOUT_MS = 120000

// One LLM call or one provider catalog walk, past the provider's own 300 s timeout.
export const LLM_CALL_TIMEOUT_MS = 300000 + SERVER_BOUND_MARGIN_MS

// The host's default wait on a worker (DEFAULT_REQUEST_TIMEOUT_SECONDS on the server).
export const LAB_REQUEST_TIMEOUT_MS = 30000

// The host's wait on a worker's interactive Codex login (NODE_LOGIN_TIMEOUT_SECONDS).
export const CODEX_LOGIN_TIMEOUT_MS = 300000

// The Grok CLI refresh and billing retry; exceeds the host's 90 s wait on a worker.
export const GROK_USAGE_TIMEOUT_MS = 120000

/** Deadline for a request the host answers after ``calls`` sequential worker requests. */
export function nodeProxiedTimeout(calls = 1, hostWaitMs = LAB_REQUEST_TIMEOUT_MS) {
  return calls * hostWaitMs + SERVER_BOUND_MARGIN_MS
}

/** Deadline for an MCP test from the ``probe_timeout`` seconds its server row carries. */
export function mcpProbeTimeout(probeTimeoutSeconds) {
  const seconds = Number(probeTimeoutSeconds)
  if (!Number.isFinite(seconds) || seconds <= 0) return SLOW_READ_TIMEOUT_MS
  return Math.ceil(seconds * 1000) + SERVER_BOUND_MARGIN_MS
}
