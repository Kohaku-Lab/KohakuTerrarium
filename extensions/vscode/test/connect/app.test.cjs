const assert = require('node:assert/strict')
const crypto = require('node:crypto')
const fs = require('node:fs')
const http = require('node:http')
const path = require('node:path')
const { once } = require('node:events')
const test = require('node:test')

const { joinApp, joinReturningApp } = require('../../src/host/connect/app.cjs')
const { Connection } = require('../../src/host/connect/connection.cjs')
const { discoverLocalKt } = require('../../src/host/connect/search.cjs')
const { PageRequests } = require('../../src/host/page/requests.cjs')
const { tempFolder } = require('../tempFolder.cjs')

const KEY = 'k'.repeat(43)
const off = { enabled: false }
const CAPABILITIES = { schema: 1, auth: { host_token: off, admin_token: off, multi_user: off } }

/** A server that opens as the one of the desktop app does: for a signature, and then for its pass. */
async function startApp(t, folder, { pass, port = 0 }) {
  const asked = []
  const json = (response, status, body, headers = {}) =>
    response.writeHead(status, { 'Content-Type': 'application/json', Connection: 'close', ...headers }).end(JSON.stringify(body))
  const server = http.createServer((request, response) => {
    asked.push(request)
    if (request.url === '/api/desktop/join') {
      const [at, nonce, signature] = String(request.headers['x-kt-join']).split('.')
      const text = `kt-join ${server.address().port} ${at} ${nonce}`
      const right = signature === crypto.createHmac('sha256', KEY).update(text).digest('hex')
      return right && Math.abs(Date.now() / 1000 - at) < 30 ? json(response, 200, { pass }) : json(response, 401, {})
    }
    if (request.headers['x-kt-program-pass'] !== pass) return json(response, 401, {}, { 'X-Auth-Required': 'launch' })
    json(response, 200, request.url === '/api/auth/capabilities' ? CAPABILITIES : { from: pass })
  })
  server.listen(port, '127.0.0.1')
  await once(server, 'listening')
  const entry = path.join(folder, 'runtime', 'host-api', `${process.pid}-${server.address().port}`)
  fs.mkdirSync(path.dirname(entry), { recursive: true })
  fs.writeFileSync(entry, '')
  const stop = async () => {
    fs.rmSync(entry, { force: true })
    server.closeAllConnections()
    if (server.listening) await new Promise((resolve) => server.close(resolve))
  }
  t.after(stop)
  return { endpoint: `http://127.0.0.1:${server.address().port}`, port: server.address().port, asked, stop }
}

test('the KT of the desktop app is joined, again after it started anew, and is gone when it ended', async (t) => {
  const folder = tempFolder('kt-app-')
  const env = { KT_CONFIG_DIR: folder }
  const find = () => discoverLocalKt({ readState: async () => null, ports: [], joinApp: () => joinApp({ env }) })
  let app = await startApp(t, folder, { pass: 'first' })
  // Without the key it is there for nobody, and hears of nobody.
  await assert.rejects(find(), { code: 'KT_NOT_RUNNING' })
  assert.equal(app.asked.length, 0)
  fs.mkdirSync(path.join(folder, 'remote-access'))
  fs.writeFileSync(path.join(folder, 'remote-access', 'control.key'), `${KEY}\n`)

  const connection = new Connection(find)
  const heard = []
  const waits = []
  const requests = new PageRequests({
    connect: () => connection.current(),
    lost: (one) => connection.lost(one),
    cookies: { load: async () => {}, header: () => '', take: async () => {} },
    post: async (message) => {
      heard.push(message)
      if (['end', 'fail'].includes(message.kt)) waits.shift()()
    },
  })
  t.after(() => requests.dispose())
  let id = 0
  /** What the page gets for a request, or "" when it fails. */
  const ask = async () => {
    const mine = ++id
    const done = new Promise((resolve) => waits.push(resolve))
    requests.handle({ kt: 'fetch', id: mine, url: '/api/x', method: 'POST', headers: [], body: new TextEncoder().encode('{}').buffer })
    await done
    const parts = heard.filter((one) => one.kt === 'part' && one.id === mine)
    return Buffer.concat(parts.map(({ data }) => Buffer.from(data))).toString()
  }

  assert.equal(await ask(), '{"from":"first"}')
  assert.equal((await connection.current()).source, 'app')
  // Its key goes nowhere, and a page in VS Code brings no address of its own.
  assert.equal(
    app.asked.some(({ rawHeaders }) => rawHeaders.join().includes(KEY) || rawHeaders.includes('Origin')),
    false,
  )

  const { port } = app
  await app.stop()
  app = await startApp(t, folder, { pass: 'second', port })
  assert.equal(await ask(), '{"from":"second"}')
  assert.equal(heard.filter((one) => one.kt === 'head').length, id)

  await app.stop()
  assert.equal(await ask(), '')
  await assert.rejects(connection.current(), { code: 'KT_NOT_RUNNING' })

  // A window opened meanwhile finds it once it is back, and waits for none that ended long ago.
  assert.equal(await joinReturningApp({ env, wait: 0 }), null)
  app = await startApp(t, folder, { pass: 'third' })
  assert.equal((await joinReturningApp({ env, wait: 0 })).pass, 'third')
  const asked = app.asked.length
  fs.utimesSync(path.join(folder, 'runtime', 'host-api'), 1, 1)
  assert.equal(await joinReturningApp({ env }), null)
  assert.equal(app.asked.length, asked)
})
