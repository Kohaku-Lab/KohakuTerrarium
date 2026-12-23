/**
 * Joins the KT of the desktop app. It lets in only its own window and programs that sign
 * with a key file of this user; the server's side is `api/auth/program_pass.py`.
 */

const crypto = require('node:crypto')
const fs = require('node:fs/promises')
const path = require('node:path')

const { configFolder } = require('./folders.cjs')
const { isPidAlive, probeCapabilities } = require('./local.cjs')
const { requiresToken, supported } = require('./search.cjs')

const JOIN_PATH = '/api/desktop/join'
const JOIN_MS = 2000
// A server that ended less than this ago may be starting again, which takes about as long as the wait.
const JUST_NOW_MS = 10_000
const WAIT_MS = 3000

/** The headers that open the KT at `connection`: its host token, and the pass of the app. */
const credentials = ({ token, pass }) => ({
  ...(token ? { 'X-KT-Host-Token': token } : {}),
  ...(pass ? { 'X-KT-Program-Pass': pass } : {}),
})

const announcements = (env) => path.join(configFolder(env), 'runtime', 'host-api')

/** The ports on which the running KTs of this user serve, as each of them wrote down. */
async function announcedPorts(env) {
  const names = await fs.readdir(announcements(env)).catch(() => [])
  const found = names.map((name) => /^(\d+)-(\d+)$/.exec(name)).filter((match) => match && isPidAlive(Number(match[1])))
  return [...new Set(found.map((match) => Number(match[2])))]
}

/** What proves to the KT on `port`, and to no other, that this program may read `key`. */
function signature(key, port) {
  const signed = `${Math.floor(Date.now() / 1000)}.${crypto.randomBytes(18).toString('base64url')}`
  const text = `kt-join ${port} ${signed.replace('.', ' ')}`
  return `${signed}.${crypto.createHmac('sha256', key).update(text).digest('hex')}`
}

async function join(key, port) {
  const endpoint = `http://127.0.0.1:${port}`
  const answer = await fetch(endpoint + JOIN_PATH, {
    method: 'POST',
    headers: { 'X-KT-Join': signature(key, port) },
    redirect: 'error',
    signal: AbortSignal.timeout(JOIN_MS),
  })
  if (!answer.ok) return null
  const { pass } = await answer.json()
  if (typeof pass !== 'string' || !pass) return null
  const capabilities = await probeCapabilities(endpoint, JOIN_MS, credentials({ pass }))
  return supported(capabilities) ? { endpoint, capabilities, source: 'app', requiresToken: requiresToken(capabilities), pass } : null
}

const readKey = (env) =>
  fs.readFile(path.join(configFolder(env), 'remote-access', 'control.key'), 'utf8').then(
    (text) => text.trim(),
    () => '',
  )

/** The KT of the desktop app, or the one of it at `endpoint`; null when there is none to join. */
async function joinApp({ env = process.env, endpoint = '' } = {}) {
  const key = await readKey(env)
  if (!key) return null
  for (const port of await announcedPorts(env)) {
    if (endpoint && Number(new URL(endpoint).port) !== port) continue
    const found = await join(key, port).catch(() => null)
    if (found) return found
  }
  return null
}

/** The same for one that ended just now, after the time it takes to start again; null at once for any other. */
async function joinReturningApp({ env = process.env, wait = WAIT_MS } = {}) {
  const changed = await fs.stat(announcements(env)).then(
    ({ mtimeMs }) => mtimeMs,
    () => 0,
  )
  if (Math.abs(Date.now() - changed) > JUST_NOW_MS || !(await readKey(env))) return null
  await new Promise((resolve) => setTimeout(resolve, wait))
  return joinApp({ env })
}

module.exports = { credentials, joinApp, joinReturningApp }
