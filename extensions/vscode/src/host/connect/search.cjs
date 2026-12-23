function normalizeDaemonEndpoint(value) {
  let url
  try {
    url = new URL(value)
  } catch {
    throw Error('Invalid daemon endpoint')
  }
  if (url.protocol !== 'http:' || !url.port || url.pathname !== '/' || url.search || url.hash) {
    throw Error('Daemon endpoint must be explicit-port HTTP')
  }
  if (url.hostname === '0.0.0.0') return `http://127.0.0.1:${url.port}`
  if (url.hostname === '[::]') return `http://[::1]:${url.port}`
  if (!['127.0.0.1', '[::1]', 'localhost'].includes(url.hostname)) {
    throw Error('Daemon endpoint is not loopback')
  }
  return url.hostname === 'localhost' ? `http://127.0.0.1:${url.port}` : url.origin
}

/** Whether the answer is one of KT's; a login with an account is the page's work. */
function supported(capabilities) {
  const auth = capabilities?.auth
  return (
    capabilities?.schema === 1 &&
    typeof auth?.host_token?.enabled === 'boolean' &&
    typeof auth?.admin_token?.enabled === 'boolean' &&
    typeof auth?.multi_user?.enabled === 'boolean'
  )
}

function requiresToken(capabilities) {
  const { enabled, loopback_bypass: bypass } = capabilities.auth?.host_token || {}
  return enabled === true && bypass !== true
}

function result(endpoint, capabilities, source) {
  return { endpoint, capabilities, source, requiresToken: requiresToken(capabilities) }
}

async function supportedCandidates(endpoints, probe) {
  const results = await Promise.all(
    endpoints.map(async (endpoint) => {
      try {
        const capabilities = await probe(endpoint)
        return supported(capabilities) ? { endpoint, capabilities } : null
      } catch {
        return null
      }
    }),
  )
  return results.filter(Boolean)
}

async function discoverLocalKt({
  readState,
  isPidAlive = () => true,
  probe,
  verifyProbe = async () => true,
  joinApp = async () => null,
  selectStrictCandidate = async (candidates) => candidates[0],
  ports = Array.from({ length: 50 }, (_, index) => 8001 + index),
  concurrency = 25,
}) {
  let state = null
  try {
    state = await readState()
  } catch {}
  if (state?.bound === true && state.url && isPidAlive(Number(state.pid || 0))) {
    try {
      const endpoint = normalizeDaemonEndpoint(state.url)
      const capabilities = await probe(endpoint)
      if (supported(capabilities)) return result(endpoint, capabilities, 'daemon')
    } catch {}
  }

  const strictCandidates = []
  // The first one that runs elsewhere, for when none runs here.
  let away = null
  for (let index = 0; index < ports.length; index += concurrency) {
    const endpoints = ports.slice(index, index + concurrency).map((port) => `http://127.0.0.1:${port}`)
    const found = await supportedCandidates(endpoints, probe)
    for (const match of found) {
      const candidate = result(match.endpoint, match.capabilities, 'probe')
      if (candidate.requiresToken) {
        strictCandidates.push(candidate)
        continue
      }
      try {
        const identity = await verifyProbe(candidate.endpoint)
        if (identity && identity.here !== false) return candidate
        if (identity) away ??= candidate
      } catch {}
    }
  }
  const app = await joinApp()
  if (app) return app
  if (away) return away
  if (strictCandidates.length) {
    const selected = await selectStrictCandidate(strictCandidates)
    if (strictCandidates.includes(selected)) return selected
    const error = Error('Local KT discovery selection cancelled')
    error.code = 'KT_DISCOVERY_CANCELLED'
    throw error
  }
  throw Object.assign(Error('No supported local KohakuTerrarium service was found'), { code: 'KT_NOT_RUNNING' })
}

module.exports = { discoverLocalKt, normalizeDaemonEndpoint, requiresToken, supported }
