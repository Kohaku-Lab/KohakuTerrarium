const fs = require('node:fs/promises')
const path = require('node:path')

const { runFolder } = require('./folders.cjs')
const { discoverLocalKt } = require('./search.cjs')

const daemonStatePath = (env) => path.join(runFolder(env), 'web.json')

async function readDaemonState(env) {
  for (let attempt = 0; attempt < 3; attempt++) {
    try {
      return JSON.parse(await fs.readFile(daemonStatePath(env), 'utf8'))
    } catch {
      if (attempt < 2) await new Promise((resolve) => setTimeout(resolve, 25))
    }
  }
  return null
}

function isPidAlive(pid) {
  if (!Number.isSafeInteger(pid) || pid < 1) return false
  try {
    process.kill(pid, 0)
    return true
  } catch (error) {
    // It lives, and belongs to somebody else.
    return error.code === 'EPERM'
  }
}

/**
 * Whether the KT that says this of itself runs on this computer: a port of another
 * one, or of WSL, may be answered at this address as well.
 */
async function runsHere({ platform, daemon, paths }) {
  if (platform?.raw && platform.raw !== process.platform) return false
  if (!isPidAlive(daemon.pid)) return false
  if (!paths?.home) return true
  return fs.stat(paths.home).then(
    () => true,
    () => false,
  )
}

async function probeCapabilities(endpoint, timeoutMs = 500, headers = {}) {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  try {
    const response = await fetch(`${endpoint}/api/auth/capabilities`, {
      signal: controller.signal,
      redirect: 'error',
      headers,
    })
    if (!response.ok) throw Error(`KT discovery failed: ${response.status}`)
    return await response.json()
  } finally {
    clearTimeout(timer)
    controller.abort()
  }
}

/** `{here}` of a KT, `here` being null when only its login could tell; false when it is none. */
async function verifyKtProbe(endpoint, timeoutMs = 500, token = '') {
  const controller = new AbortController()
  const timer = setTimeout(() => controller.abort(), timeoutMs)
  try {
    const response = await fetch(`${endpoint}/api/catalog/server-info/diagnostics`, {
      signal: controller.signal,
      redirect: 'error',
      headers: token ? { 'X-KT-Host-Token': token } : {},
    })
    // Only an account may ask further; its login is the page's work.
    if (response.status === 401 && response.headers.get('x-auth-required') === 'user') return { here: null }
    if (!response.ok) {
      const error = Error(`KT identity verification failed: ${response.status}`)
      error.status = response.status
      throw error
    }
    const body = await response.json()
    if (typeof body?.version !== 'string' || !Number.isSafeInteger(body.daemon?.pid) || typeof body.daemon.mode !== 'string') return false
    return { here: await runsHere(body) }
  } finally {
    clearTimeout(timer)
    controller.abort()
  }
}

function discoverInstalledKt({ joinApp, selectStrictCandidate } = {}) {
  return discoverLocalKt({
    readState: () => readDaemonState(),
    isPidAlive,
    probe: probeCapabilities,
    verifyProbe: verifyKtProbe,
    joinApp,
    selectStrictCandidate,
  })
}

module.exports = {
  daemonStatePath,
  discoverInstalledKt,
  isPidAlive,
  probeCapabilities,
  readDaemonState,
  verifyKtProbe,
}
