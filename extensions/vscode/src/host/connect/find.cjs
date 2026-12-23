/** Finds the KT of this computer, or takes the address the user gave. */

const { credentials, joinApp } = require('./app.cjs')
const { discoverInstalledKt, probeCapabilities, verifyKtProbe } = require('./local.cjs')
const { requiresToken, supported } = require('./search.cjs')
const { resolveLocalConnection } = require('./token.cjs')

const ADDRESS_KEY = 'kohakuterrarium.connection'
const TOKEN_KEY = 'kohakuterrarium.hostToken'

/** The origin of a KT on this computer; throws for any other address. */
function localEndpoint(value) {
  let url = null
  try {
    url = new URL(value)
  } catch {
    /* reported below */
  }
  const plain = url && url.pathname === '/' && !url.username && !url.password && !url.search && !url.hash
  if (!plain || url.protocol !== 'http:' || !['127.0.0.1', '[::1]', 'localhost'].includes(url.hostname) || !url.port)
    throw Error('The address must be http://127.0.0.1: and a port')
  return url.origin
}

async function ask(connection, path, signal) {
  const answer = await fetch(connection.endpoint + path, { headers: credentials(connection), redirect: 'error', signal })
  if (answer.status === 401 && answer.headers.get('x-auth-required') !== 'user')
    throw Object.assign(Error('KT refused the token'), { status: 401 })
  return answer.ok && answer.headers.get('content-type')?.includes('json') ? answer.json() : {}
}

/** The version of the KT at `connection`, or "" when it does not say. */
async function versionOf(connection, signal) {
  for (const path of ['/api/auth/host', '/api/catalog/server-info', '/api/catalog/server-info/diagnostics']) {
    const { version } = await ask(connection, path, signal)
    if (typeof version === 'string') return version
  }
  return ''
}

function createFinder({ vscode, context, t }) {
  const { window } = vscode
  let lastIsApp = false

  const askToken = (endpoint) =>
    window.showInputBox({
      prompt: t('KohakuTerrarium at {0} wants its host token', endpoint),
      password: true,
      ignoreFocusOut: true,
    })

  async function known(endpoint) {
    const app = await joinApp({ endpoint })
    if (app) return app
    const capabilities = await probeCapabilities(endpoint)
    if (!supported(capabilities)) throw Error(`${endpoint} is no KohakuTerrarium`)
    return { endpoint, capabilities, source: 'manual', requiresToken: requiresToken(capabilities) }
  }

  const discover = () =>
    discoverInstalledKt({
      joinApp,
      async selectStrictCandidate(candidates) {
        const picked = await window.showQuickPick(
          candidates.map((candidate) => ({ label: candidate.endpoint, candidate })),
          { placeHolder: t('Which one is your KohakuTerrarium? It gets your host token.'), ignoreFocusOut: true },
        )
        return picked?.candidate
      },
    })

  /**
   * `{endpoint, token, pass, version, here, app}` of the KT to work with. `here` is false when
   * it runs elsewhere; `app` is true for the one of the desktop app, which opens with `pass`.
   */
  async function find() {
    const { manual, endpoint } = context.workspaceState.get(ADDRESS_KEY) || {}
    let version = ''
    let here = true
    const connection = await resolveLocalConnection({
      discover: () => (manual && endpoint ? known(localEndpoint(endpoint)) : discover()),
      getStoredToken: () => context.secrets.get(TOKEN_KEY),
      promptToken: (local) => askToken(local.endpoint),
      storeToken: (token) => context.secrets.store(TOKEN_KEY, token),
      async verify(one, { signal }) {
        if (one.source !== 'daemon' && one.source !== 'app') {
          const identity = await verifyKtProbe(one.endpoint, 2000, one.token).catch((error) => {
            // An address the user gave holds without it.
            if (one.source === 'manual' && error.status !== 401) return { here: null }
            throw error
          })
          if (!identity) throw Error('KT identity verification failed')
          here = identity.here !== false
        }
        version = await versionOf(one, signal)
      },
    })
    lastIsApp = connection.source === 'app'
    return { ...connection, version, here, app: lastIsApp }
  }

  return {
    find,
    /** Whether the KT found last is the one of the desktop app, which may be starting again. */
    wasApp: () => lastIsApp,
    /** The address the user gave, or "". */
    given() {
      const { manual, endpoint } = context.workspaceState.get(ADDRESS_KEY) || {}
      return (manual && endpoint) || ''
    },
    /** Let the user give the address of a KT; false when they gave none. */
    async chooseAddress() {
      const { endpoint } = context.workspaceState.get(ADDRESS_KEY) || {}
      const typed = await window.showInputBox({
        prompt: t('Address of KohakuTerrarium on this computer'),
        value: endpoint || 'http://127.0.0.1:8001',
        ignoreFocusOut: true,
      })
      if (!typed) return false
      await known(localEndpoint(typed.trim()))
      await context.workspaceState.update(ADDRESS_KEY, { endpoint: localEndpoint(typed.trim()), manual: true })
      return true
    },
    findByItself: () => context.workspaceState.update(ADDRESS_KEY, undefined),
  }
}

module.exports = { createFinder, localEndpoint, versionOf }
