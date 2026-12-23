const assert = require('node:assert/strict')
const { once } = require('node:events')
const http = require('node:http')
const test = require('node:test')
const { WebSocketServer } = require('ws')

const { Connection } = require('../../src/host/connect/connection.cjs')
const { Cookies } = require('../../src/host/page/cookies.cjs')
const { PageRequests } = require('../../src/host/page/requests.cjs')

/** The other end of the messages: what the bridge of the page would hear. */
class Page {
  constructor() {
    this.heard = []
    this.waiting = []
  }

  post = async (message) => {
    this.heard.push(message)
    this.waiting.forEach((look) => look())
  }

  async until(kt, id) {
    for (;;) {
      const found = this.heard.find((one) => one.kt === kt && one.id === id)
      if (found) return found
      await new Promise((resolve) => this.waiting.push(resolve))
    }
  }

  text(id) {
    const parts = this.heard.filter((one) => one.kt === 'part' && one.id === id)
    return Buffer.concat(parts.map(({ data }) => Buffer.from(data))).toString()
  }
}

async function serve(t, answer) {
  const server = http.createServer(answer)
  const sockets = new WebSocketServer({ noServer: true })
  server.on('upgrade', (request, socket, head) => {
    if (request.url !== '/api/ws/echo')
      return socket.end('HTTP/1.1 404 Not Found\r\nX-KT-Unknown-Route: 2.9.0\r\nContent-Length: 0\r\n\r\n')
    sockets.handleUpgrade(request, socket, head, (one) => one.on('message', (data, binary) => one.send(data, { binary })))
  })
  server.listen(0, '127.0.0.1')
  await once(server, 'listening')
  const stop = async () => {
    for (const one of sockets.clients) one.terminate()
    server.closeAllConnections()
    if (server.listening) await new Promise((resolve) => server.close(resolve))
  }
  t.after(stop)
  return { endpoint: `http://127.0.0.1:${server.address().port}`, stop }
}

test('a page works with its KT: login, a long answer, a request given up, sockets, and a KT that came back elsewhere', async (t) => {
  const asked = []
  let dropped
  const gone = new Promise((resolve) => (dropped = resolve))
  const answer = (request, response) => {
    asked.push(request)
    if (request.url === '/api/auth/login') {
      let body = ''
      request.on('data', (chunk) => (body += chunk))
      request.on('end', () => {
        response.writeHead(200, { 'Set-Cookie': 'kt_session=abc; HttpOnly; Path=/', 'Content-Type': 'application/json' })
        response.end(body)
      })
    } else if (request.url === '/api/long') {
      const block = Buffer.alloc(1024 * 1024, 'x')
      for (let n = 0; n < 12; n++) response.write(block)
      response.end('end')
    } else if (request.url === '/api/endless') {
      response.write('first')
      response.on('close', dropped)
    } else if (request.url === '/api/auth/capabilities' && isKt) {
      response.setHeader('Content-Type', 'application/json')
      response.end(JSON.stringify({ schema: 1, auth: { host_token: off, admin_token: off, multi_user: off } }))
    } else response.end('hello')
  }
  const off = { enabled: false }
  let isKt = false
  let place = await serve(t, answer)
  let looks = 0
  const connection = new Connection(async () => {
    looks++
    return { endpoint: place.endpoint, token: 'host-token', version: '3.0.0' }
  })
  const secrets = new Map()
  const kept = { get: async (key) => secrets.get(key), store: async (key, value) => void secrets.set(key, value) }
  const page = new Page()
  const requests = new PageRequests({
    connect: () => connection.current(),
    lost: (one) => connection.lost(one),
    cookies: new Cookies(kept, 'cookies'),
    post: page.post,
  })
  t.after(() => requests.dispose())

  const headers = [
    ['content-type', 'application/json'],
    ['origin', 'vscode-webview://x'],
  ]
  const body = new TextEncoder().encode('{"name":"a"}').buffer
  requests.handle({ kt: 'fetch', id: 1, url: '/api/auth/login', method: 'POST', headers, body })
  const head = await page.until('head', 1)
  await page.until('end', 1)
  assert.equal(page.text(1), '{"name":"a"}')
  // The page's origin is no concern of KT, and the login never reaches the page.
  assert.equal(asked[0].headers.origin, undefined)
  assert.equal(asked[0].headers['x-kt-host-token'], 'host-token')
  assert.equal(
    head.headers.some(([name]) => name === 'set-cookie'),
    false,
  )

  requests.handle({ kt: 'fetch', id: 2, url: '/api/long', method: 'GET', headers: [] })
  await page.until('end', 2)
  assert.equal(page.text(2).length, 12 * 1024 * 1024 + 3)
  assert.equal(asked[1].headers.cookie, 'kt_session=abc')

  requests.handle({ kt: 'fetch', id: 3, url: '/api/endless', method: 'GET', headers: [] })
  await page.until('part', 3)
  requests.handle({ kt: 'drop', id: 3 })
  await gone

  requests.handle({ kt: 'socket', id: 4, url: '/api/ws/echo', protocols: [] })
  await page.until('opened', 4)
  requests.handle({ kt: 'say', id: 4, data: 'ping' })
  assert.equal((await page.until('heard', 4)).data, 'ping')
  requests.handle({ kt: 'socket', id: 5, url: '/api/ws/new', protocols: [] })
  assert.equal((await page.until('closed', 5)).unknownRoute, '2.9.0')

  // Another address is asked only when it is one of a KT.
  const other = await serve(t, answer)
  const ask = (id) => requests.handle({ kt: 'fetch', id, url: `${other.endpoint}/api/x`, method: 'GET', headers: [] })
  ask(8)
  await page.until('fail', 8)
  isKt = true
  ask(9)
  await page.until('end', 9)
  assert.equal(page.text(9), 'hello')

  await place.stop()
  assert.equal((await page.until('closed', 4)).code, 1006)
  place = await serve(t, answer)
  requests.handle({ kt: 'fetch', id: 6, url: '/api/x', method: 'GET', headers: [] })
  await page.until('fail', 6)
  requests.handle({ kt: 'fetch', id: 7, url: '/api/x', method: 'GET', headers: [] })
  await page.until('end', 7)
  assert.equal(page.text(7), 'hello')
  assert.equal(looks, 2)
})
