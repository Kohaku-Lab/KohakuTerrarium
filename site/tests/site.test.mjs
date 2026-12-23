import assert from 'node:assert/strict'
import { execFile } from 'node:child_process'
import fs from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import { after, before, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { promisify } from 'node:util'
import docs from '../../docs/docs.config.js'
import config from '../docs.config.js'
import family from '../src/data/family.mjs'
import printed from '../src/data/printed.json' with { type: 'json' }
import release from '../src/data/release.json' with { type: 'json' }
import teams from '../src/data/teams.json' with { type: 'json' }

const site = fileURLToPath(new URL('..', import.meta.url))
const LANGUAGES = ['en', 'zh-TW', 'zh-CN']
let out, files

const read = (name) => fs.readFile(path.join(out, name), 'utf8')
const pick = (html, pattern) => html.match(pattern)?.[1]

before(async () => {
  out = path.join(await fs.mkdtemp(path.join(os.tmpdir(), 'kt-site-')), 'dist')
  const cli = path.join(site, 'node_modules/kohaku-docs/scripts/cli.mjs')
  await promisify(execFile)(process.execPath, [cli, 'build', path.join(site, '../docs'), '--config', path.join(site, 'docs.config.js'), '--out-dir', out, '--strict'])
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

test('the front page shows the ways in apart, and everything on it can be read without its script', async () => {
  for (const code of LANGUAGES) {
    const page = (await read(`${code}.html`)).replace(/<script\b.*?<\/script>/gs, '')
    const terminal = page.slice(page.indexOf('id="start-terminal"'), page.indexOf('id="start-app"'))
    const app = page.slice(page.indexOf('id="start-app"'), page.indexOf('id="next-h"'))
    assert.match(terminal, /install\.sh \| sh.*install\.ps1 \| iex/s)
    assert.doesNotMatch(terminal, /#app/)
    assert.doesNotMatch(app, /install\.(?:sh|ps1)|kt-ui|kt serve/)
    for (const [key, { cmd, src }] of Object.entries(teams)) {
      const item = page.slice(page.indexOf(`data-team="${key}"`)).split('</li>')[0]
      assert.ok(item.includes(cmd) && item.includes(`href="${src}"`), key)
    }
    assert.equal(page.split('data-creature=').length - 1, Object.keys(family).length)
  }
})

test('the shelf and the family tree show no config of a team, and each creature says what is its own', async () => {
  const page = await read('en.html')
  const shelf = page.slice(page.indexOf('id="shelf"'), page.indexOf('id="evolution"'))
  assert.doesNotMatch(shelf, /base_config|output_wiring|\.yaml/)
  const sheet = (name) => page.slice(page.indexOf(`data-creature="${name}"`)).split('</li>')[0]
  const own = (name) => [...sheet(name).matchAll(/<div class="own"><dt>([^<]+)/g)].map((match) => match[1])
  assert.deepEqual(own('general'), [])
  assert.deepEqual(own('swe'), ['Skin', 'Horns'])
  assert.deepEqual(own('my-swe'), ['Spines'])
  assert.equal(sheet('root').split('<dd>dropped').length - 1, 2)
})

test('the session page has the six moments, with screens in both themes', async () => {
  for (const code of LANGUAGES) {
    const page = await read(`${code}/session.html`)
    assert.equal(page.split('<article data-states=').length - 1, 6)
    for (const name of ['graph', 'chat', 'gate']) for (const theme of ['light', 'dark']) {
      const address = pick(page, new RegExp(`class="when-${theme}" src="/([^"]*${name}-${theme}[^"]*)"`))
      assert.ok(files.has(address), `${code} ${name} ${theme}`)
    }
  }
})

test('the scenes of the front page name tools that KT has', async () => {
  const story = await fs.readFile(path.join(site, 'src/client/home/story.js'), 'utf8')
  const calls = [...story.matchAll(/ call: '(\w+)/g)].map((match) => match[1])
  assert.equal(calls.length, 5)
  for (const name of calls) await fs.access(path.join(site, '../src/kohakuterrarium/builtin_skills/tools', `${name}.md`))
})

test('the build page shows each piece of code as it is, how long it is and what it prints', async () => {
  const text = (html) => html.replace(/<[^>]+>/g, '').replaceAll('&lt;', '<').replaceAll('&gt;', '>').replaceAll('&quot;', '"').replaceAll('&amp;', '&')
  const folder = path.join(site, 'src/snippets')
  const pieces = (await fs.readdir(folder)).filter((name) => /\.(?:py|mjs)$/.test(name))
  assert.deepEqual(Object.keys(printed.jobs).sort(), [...pieces.map((name) => name.split('.')[0]), 'mcp'].sort())
  for (const code of LANGUAGES) {
    const page = await read(`${code}/build.html`)
    for (const piece of pieces) {
      const name = piece.split('.')[0]
      const source = (await fs.readFile(path.join(folder, piece), 'utf8')).replaceAll('\r\n', '\n').trim()
      const sheet = page.slice(page.indexOf(`id="job-${name}"`)).split('</article>')[0]
      assert.equal(text(pick(sheet, /<pre class="source"[^>]*>(.*?)<\/pre>/s)), source, name)
      assert.ok(text(sheet).includes(printed.jobs[name].trim()), name)
      const lines = source.split('\n').filter((line) => line.trim()).length
      assert.match(page, new RegExp(`<button type="button" data-job="${name}"[^>]*>[^<]*(?:&[^<]*)*<small>${lines} `), name)
    }
    assert.equal(page.split('<article id="job-').length - 1, 11)
    assert.equal(page.split('<div class="part').length - 1 - page.split('<div class="parts').length + 1, 10)
  }
})

test('the front page and the menu lead to the build page', async () => {
  for (const code of LANGUAGES) {
    const page = await read(`${code}.html`)
    assert.ok(pick(page, /<nav class="top-nav"[^>]*>(.*?)<\/nav>/s).includes(`href="/${code}/build"`))
    assert.ok(page.slice(page.indexOf('class="site front"')).includes(`href="/${code}/build"`))
  }
})

test('the website lists every page of the docs, and the settings of the docs alone hold nothing of the website', () => {
  const listed = (items) => items.flatMap((item) => (item.items ? listed(item.items) : [item.file || item]))
  for (const code of LANGUAGES) {
    const here = new Set(listed(config.locales[code].sidebar))
    assert.deepEqual(listed(docs.locales[code].sidebar).filter((file) => !here.has(file)), [], code)
    assert.equal(docs.locales[code].site.nav, undefined)
  }
  assert.equal(docs.pages, undefined)
  assert.equal(docs.redirects, undefined)
})

test('a shared link brings a picture in the language of the page', async () => {
  const picture = async (name) => pick(await read(name), /<meta property="og:image" content="https:\/\/terrarium\.kohaku-lab\.org\/([^"]+)">/)
  for (const code of LANGUAGES) {
    for (const [page, card] of [[`${code}.html`, 'home'], [`${code}/docs.html`, 'home'], [`${code}/build.html`, 'build']]) {
      const name = await picture(page)
      assert.match(name, new RegExp(`${card}-${code}\\.png$`), page)
      const file = await fs.readFile(path.join(out, name))
      assert.deepEqual([file.readUInt32BE(16), file.readUInt32BE(20)], [1200, 630], name)
    }
  }
  assert.match(await picture('index.html'), /home-en\.png$/)
})

test('every page of the site links its own styles', async () => {
  for (const [name, rule] of [['en.html', '.kc-skin'], ['en.html', '.water'], ['en/session.html', '.kc-skin'], ['en/session.html', '.tty'], ['en/build.html', '.kc-skin'], ['en/build.html', '.atlas'], ['en/download.html', '.ways']]) {
    const styles = [...(await read(name)).matchAll(/<link rel="stylesheet" href="\/([^"]+)"/g)].map((match) => match[1])
    assert.ok((await Promise.all(styles.map(read))).join('').includes(rule), `${name} ${rule}`)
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
