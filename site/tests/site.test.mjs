import assert from 'node:assert/strict'
import { execFile } from 'node:child_process'
import fs from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import { after, before, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { promisify } from 'node:util'
import release from '../src/data/release.json' with { type: 'json' }

const site = fileURLToPath(new URL('..', import.meta.url))
const LANGUAGES = ['en', 'zh-TW', 'zh-CN']
let out, files

const read = (name) => fs.readFile(path.join(out, name), 'utf8')
const pick = (html, pattern) => html.match(pattern)?.[1]

before(async () => {
  out = path.join(await fs.mkdtemp(path.join(os.tmpdir(), 'kt-site-')), 'dist')
  const cli = path.join(site, 'node_modules/kohaku-docs/scripts/cli.mjs')
  await promisify(execFile)(process.execPath, [cli, 'build', path.join(site, '../docs'), '--config', path.join(site, '../docs/docs.config.js'), '--out-dir', out, '--strict'])
  files = new Set((await fs.readdir(out, { recursive: true })).map((name) => name.replaceAll('\\', '/')))
})
after(() => fs.rm(path.dirname(out), { recursive: true, force: true }))

test('every link of every page leads to a page, a file, a redirect or a heading that exists', async () => {
  const moved = (await read('_redirects')).trim().split('\n').map((line) => line.split(' ')[0])
  const ids = new Map()
  const dead = []
  const pages = [...files].filter((name) => name.endsWith('.html'))
  const idsOf = async (name) => {
    if (!ids.has(name)) ids.set(name, new Set([...(await read(name)).matchAll(/ id="([^"]+)"/g)].map((match) => match[1])))
    return ids.get(name)
  }
  for (const name of pages) {
    for (const [, address] of (await read(name)).matchAll(/ (?:href|src)="((?:\/|#)[^"]*)"/g)) {
      const [route, hash] = decodeURI(address).split('#')
      const target = !route ? name : [route.slice(1), `${route.slice(1)}.html`, `${route.slice(1)}/index.html`].find((entry) => files.has(entry) && path.extname(entry))
      if (!target) {
        if (!moved.includes(route)) dead.push(`${name}: ${address}`)
      } else if (hash && target.endsWith('.html') && !address.startsWith('#icon-') && !(await idsOf(target)).has(hash)) dead.push(`${name}: ${address}`)
    }
  }
  assert.deepEqual([...new Set(dead.map((entry) => entry.split(': ')[1]))], [])
})

test('no page loads anything from another host', async () => {
  for (const name of [...files].filter((entry) => /\.(?:html|css)$/.test(entry))) {
    assert.doesNotMatch(await read(name), /<(?:script|img|iframe|source)[^>]+src="(?:https?:)?\/\/|<link rel="(?:stylesheet|preload|icon)"[^>]+href="(?:https?:)?\/\/|url\(["']?https?:|@import ["']http/, name)
  }
})

test('the download page keeps the two products apart and offers each file once', async () => {
  for (const code of LANGUAGES) {
    const page = await read(`${code}/download.html`)
    const terminal = page.slice(page.indexOf('id="terminal"'), page.indexOf('id="app"'))
    const app = page.slice(page.indexOf('id="app"'), page.indexOf('id="phone"'))
    assert.match(terminal, /install\.sh \| sh/)
    assert.match(terminal, /install\.ps1 \| iex/)
    assert.doesNotMatch(terminal, /releases\/download/)
    assert.doesNotMatch(app, /install\.(?:sh|ps1)|kt-ui|kt serve/)
    for (const file of release.files) {
      assert.equal(app.split(`href="${file.url}"`).length, 2, file.name)
      assert.ok(page.includes(file.sha256), file.name)
    }
    assert.ok(page.includes(release.android.url))
    assert.ok(page.includes(release.image))
  }
})

test('the site and the docs have one header', async () => {
  for (const code of LANGUAGES) {
    const [own, docs] = await Promise.all([read(`${code}/download.html`), read(`${code}/docs.html`)])
    const nav = (html) => pick(html, /<nav class="top-nav"[^>]*>(.*?)<\/nav>/s).replaceAll(' aria-current="page"', '')
    assert.equal(nav(own), nav(docs))
    assert.equal(pick(own, /(<a class="brand".*?<\/a>)/s), pick(docs, /(<a class="brand".*?<\/a>)/s))
  }
})

test('the short addresses of the installers lead to the release that holds them', async () => {
  const rules = await read('_redirects')
  for (const name of ['install.sh', 'install.ps1']) {
    assert.match(rules, new RegExp(`^/${name.replace('.', '\\.')} https://github\\.com/Kohaku-Lab/KohakuTerrarium/releases/download/manifests-stable/${name.replace('.', '\\.')} 302$`, 'm'))
  }
})
