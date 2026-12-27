import assert from 'node:assert/strict'
import { afterEach, test } from 'node:test'
import { onRequestGet } from '../functions/get/[[path]].js'
import { sha256 } from '../src/get/copies.mjs'
import { INDEX_TYPE } from '../src/get/places.mjs'

const OLD = 'a'.repeat(40)
const NEW = 'b'.repeat(40)
const REGISTRY = `schema_version: 1
packages:
  - name: plant-shop
    repo: https://github.com/someone/plant-shop
    versions:
      - tag: v2.0.0
        commit: ${NEW}
      - tag: v1.0.0
        commit: ${OLD}
      - tag: v0.9.0
`
const AT = 'https://github.com/someone/plant-shop'
const MARKET = 'https://raw.githubusercontent.com/Kohaku-Lab/TerrariumMarket/main/registry.yaml'
const RELEASES = 'https://github.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable'
const real = globalThis.fetch
afterEach(() => (globalThis.fetch = real))

/** The site with `built` in its last build, while the internet holds `there`. */
function site(built, there) {
  const answer = (files, name) => (name in files ? new Response(files[name]) : new Response('', { status: 404 }))
  globalThis.fetch = async (url) => {
    if (!there) throw new TypeError('no way')
    return answer(there, String(url))
  }
  return async (name) => {
    const env = { ASSETS: { fetch: async (url) => answer(built, new URL(url).pathname) } }
    const said = await onRequestGet({ request: new Request(`https://site.test/get/${name}`), env, params: { path: name.split('/') } })
    return said.ok ? said.text() : said.status
  }
}

test('a list is the one of now, and that of the last build when GitHub is away', async () => {
  const built = { '/get/releases/stable/stable.json': 'old' }
  assert.equal(await site(built, { [`${RELEASES}/stable.json`]: 'new' })('releases/stable/stable.json'), 'new')
  assert.equal(await site(built, null)('releases/stable/stable.json'), 'old')
})

test('a package that came after the build has its copy and its checksum', async () => {
  const built = { '/get/packages/copies.json': JSON.stringify({ copies: { [`${AT}@${OLD}`]: { file: `plant-shop/${OLD}.zip`, sha256: 'x' } } }), [`/get/packages/plant-shop/${OLD}.zip`]: 'one' }
  const get = site(built, { [MARKET]: REGISTRY, [`https://codeload.github.com/someone/plant-shop/zip/${NEW}`]: 'two', 'https://codeload.github.com/someone/plant-shop/zip/refs/tags/v0.9.0': 'three' })
  const { copies } = JSON.parse(await get('packages/copies.json'))
  assert.deepEqual(copies[`${AT}@${NEW}`], { file: `plant-shop/${NEW}.zip`, sha256: await sha256(new TextEncoder().encode('two')) })
  assert.equal(copies[`${AT}@${OLD}`].sha256, 'x')
  const files = [OLD, NEW, 'v0.9.0'].map((ref) => copies[`${AT}@${ref}`].file)
  assert.deepEqual(await Promise.all(files.map((file) => get(`packages/${file}`))), ['one', 'two', 'three'])
})

test('a library has the files of a mirror and the checksums of PyPI', async () => {
  const at = 'https://files.pythonhosted.org/packages/95/6b/x/thing-1.0.whl'
  const files = [{ 'core-metadata': { sha256: 'm' }, 'data-dist-info-metadata': false, filename: 'thing-1.0.whl', hashes: { sha256: 'h' }, url: at }]
  globalThis.fetch = async (url) => new Response(url === 'https://pypi.org/simple/the-thing/' ? JSON.stringify({ meta: {}, files }) : '', { headers: { 'Content-Type': INDEX_TYPE } })
  const said = await onRequestGet({ request: new Request('https://site.test/'), env: {}, params: { path: ['pypi', 'aliyun', 'The_Thing', ''] } })
  assert.equal(said.headers.get('Content-Type'), INDEX_TYPE)
  assert.deepEqual((await said.json()).files, [{ filename: 'thing-1.0.whl', hashes: { sha256: 'h' }, url: 'https://mirrors.aliyun.com/pypi/packages/95/6b/x/thing-1.0.whl' }])
})

test('nothing else of the internet is handed on', async () => {
  const get = site({}, new Proxy({ [MARKET]: REGISTRY }, { has: () => true, get: (files, name) => files[name] ?? 'anything' }))
  for (const name of ['releases/stable/other.exe', 'releases/../../x', 'packages/plant-shop/' + 'c'.repeat(40) + '.zip', 'https://evil.test/', 'market/x', 'pypi/evil/x', 'pypi/aliyun/../x', 'pypi/constructor/x', '']) assert.equal(await get(name), 404, name)
})
