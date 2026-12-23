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

async function serve(t, answer, { port = 0, upgrade } = {}) {
  const server = http.createServer(answer)
  const sockets = new WebSocketServer({ noServer: true })
  server.on('upgrade', (request, socket, head) => {
    if (upgrade?.(request, socket)) return
    if (request.url !== '/api/ws/echo')
      return socket.end('HTTP/1.1 404 Not Found\r\nX-KT-Unknown-Route: 2.9.0\r\nContent-Length: 0\r\n\r\n')
    sockets.handleUpgrade(request, socket, head, (one) => one.on('message', (data, binary) => one.send(data, { binary })))
  })
  server.listen(port, '127.0.0.1')
  await once(server, 'listening')
  const stop = async () => {
    for (const one of sockets.clients) one.terminate()
    server.closeAllConnections()
    if (server.listening) await new Promise((resolve) => server.close(resolve))
  }
  t.after(stop)
  return { endpoint: `http://127.0.0.1:${server.address().port}`, port: server.address().port, stop }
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
    } else response.end('hello')
  }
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

test('another KT answers the page, and what any other service says never reaches it', async (t) => {
  const asked = []
  const secret = (request, response) => {
    asked.push(request.url)
    response.end('secret')
  }
  const hush = { upgrade: (request) => void asked.push(request.url) }
  const service = await serve(t, secret, hush)

  const off = { enabled: false }
  const kt = (request, response) => {
    if (request.url === '/api/auth/capabilities') {
      response.setHeader('Content-Type', 'application/json')
      return response.end(JSON.stringify({ schema: 1, auth: { host_token: off, admin_token: off, multi_user: off } }))
    }
    if (request.url === '/api/away') return response.writeHead(302, { Location: `${service.endpoint}/api/x` }).end()
    response.end('hello')
  }
  const away = (request, socket) => {
    if (request.url !== '/api/ws/away') return false
    const place = service.endpoint.replace('http', 'ws')
    return socket.end(`HTTP/1.1 302 Found\r\nLocation: ${place}/api/ws/echo\r\nContent-Length: 0\r\n\r\n`)
  }
  const other = await serve(t, kt, { upgrade: away })
  // Its way to look like a KT is to send the question on to one.
  const pretender = await serve(t, (request, response) => {
    if (request.url !== '/api/auth/capabilities') return secret(request, response)
    response.writeHead(302, { Location: other.endpoint + request.url }).end()
  })

  const page = new Page()
  const requests = new PageRequests({
    connect: async () => ({ endpoint: other.endpoint, token: '', version: '3.0.0' }),
    lost: () => {},
    cookies: { load: async () => {}, header: () => '', take: async () => {} },
    post: page.post,
  })
  t.after(() => requests.dispose())
  let id = 0
  /** How a request of the page ends: with an answer, or without one. */
  const ends = async (message) => {
    requests.handle({ ...message, id: ++id })
    return (await Promise.race(['end', 'fail', 'opened', 'closed'].map((kt) => page.until(kt, id)))).kt
  }
  const fetch = (url) => ends({ kt: 'fetch', url, method: 'GET', headers: [] })
  const socket = (url) => ends({ kt: 'socket', url, protocols: [] })
  const ws = (place) => place.endpoint.replace('http', 'ws')

  assert.equal(await fetch(`${other.endpoint}/api/x`), 'end')
  assert.equal(page.text(id), 'hello')
  assert.equal(await socket(`${ws(other)}/api/ws/echo`), 'opened')

  for (const place of [service, pretender]) {
    assert.equal(await fetch(`${place.endpoint}/api/x`), 'fail')
    assert.equal(await socket(`${ws(place)}/api/ws/echo`), 'closed')
  }
  for (const from of ['', other.endpoint]) {
    assert.equal(await fetch(`${from}/api/away`), 'end')
    assert.equal(await socket(`${from.replace('http', 'ws')}/api/ws/away`), 'closed')
  }

  // Another program takes the place of a KT that ended.
  await other.stop()
  const heir = await serve(t, secret, { ...hush, port: other.port })
  assert.equal(await socket(`${ws(heir)}/api/ws/echo`), 'closed')
  assert.equal(await fetch(`${heir.endpoint}/api/x`), 'fail')

  assert.deepEqual([...new Set(asked)], ['/api/auth/capabilities'])
  assert.equal(JSON.stringify(page.heard).includes('secret'), false)
  for (let one = 1; one <= id; one++) assert.notEqual(page.text(one), 'secret')
})
