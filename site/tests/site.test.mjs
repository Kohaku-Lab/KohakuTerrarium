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
import recordings from '../src/data/recordings.json' with { type: 'json' }
import { replayOf } from '../src/data/replays.mjs'
import release from '../src/data/release.json' with { type: 'json' }
import teams from '../src/data/teams.json' with { type: 'json' }
import { candidate, soon } from '../src/coming.mjs'
import { NEWS } from '../src/menu.mjs'
import { install } from '../src/pages/install.mjs'
import { systemOf } from '../src/system.mjs'
import { wordsFor } from '../src/words/index.mjs'
import { strangers } from '../src/words/rows.mjs'

const site = fileURLToPath(new URL('..', import.meta.url))
const LANGUAGES = ['en', 'zh-TW', 'zh-CN']
let out, files

const read = (name) => fs.readFile(path.join(out, name), 'utf8')
const pick = (html, pattern) => html.match(pattern)?.[1]

before(async () => {
  out = path.join(await fs.mkdtemp(path.join(os.tmpdir(), 'kt-site-')), 'dist')
  const cli = path.join(site, 'node_modules/kohaku-docs/scripts/cli.mjs')
  await promisify(execFile)(process.execPath, [cli, 'build', path.join(site, '../docs'), '--config', path.join(site, 'docs.config.js'), '--out-dir', out])
  files = new Set((await fs.readdir(out, { recursive: true })).map((name) => name.replaceAll('\\', '/')))
})
after(() => fs.rm(path.dirname(out), { recursive: true, force: true }))

test('every link of every page leads to a page, a file, a redirect or a heading that exists', async () => {
  const moved = (await read('_redirects')).trim().split('\n').map((line) => line.split(' ')[0])
  const ids = new Map()
  const dead = []
  const strange = new Set()
  const pages = [...files].filter((name) => name.endsWith('.html'))
  const idsOf = async (name) => {
    if (!ids.has(name)) ids.set(name, new Set([...(await read(name)).matchAll(/ id="([^"]+)"/g)].map((match) => match[1])))
    return ids.get(name)
  }
  for (const name of pages) {
    for (const [, address] of (await read(name)).matchAll(/<[a-z][^<>]*? (?:href|src)="([^"]*)"/g)) if (!/^(?:\/|#|https?:\/\/|mailto:|data:)/.test(address)) strange.add(address)
    for (const [, address] of (await read(name)).matchAll(/ (?:href|src)="((?:\/|#)[^"]*)"/g)) {
      const [route, hash] = decodeURI(address).split('#')
      const target = !route ? name : [route.slice(1), `${route.slice(1)}.html`, `${route.slice(1)}/index.html`].find((entry) => files.has(entry) && path.extname(entry))
      if (!target) {
        if (!moved.includes(route)) dead.push(`${name}: ${address}`)
      } else if (hash && target.endsWith('.html') && !address.startsWith('#icon-') && !(await idsOf(target)).has(hash)) dead.push(`${name}: ${address}`)
    }
  }
  assert.deepEqual([...new Set(dead.map((entry) => entry.split(': ')[1]))], [])
  assert.deepEqual([...strange], [])
})

test('no page loads anything from another host', async () => {
  for (const name of [...files].filter((entry) => /\.(?:html|css)$/.test(entry))) {
    assert.doesNotMatch(await read(name), /<(?:script|img|iframe|source)[^>]+src="(?:https?:)?\/\/|<link rel="(?:stylesheet|preload|icon)"[^>]+href="(?:https?:)?\/\/|url\(["']?https?:|@import ["']http/, name)
  }
})

/** The products whose files for a Mac are still to come. */
const later = release.later ?? []

test('the download page keeps the two products apart and offers each file once', async () => {
  for (const code of LANGUAGES) {
    const page = await read(`${code}/download.html`)
    const terminal = page.slice(page.indexOf('id="terminal"'), page.indexOf('id="app"'))
    const app = page.slice(page.indexOf('id="app"'), page.indexOf('id="phone"'))
    assert.match(terminal, /install\.sh \| sh/)
    assert.match(terminal, /install\.ps1 \| iex/)
    assert.doesNotMatch(terminal, /releases\/download/)
    assert.doesNotMatch(app, /install\.(?:sh|ps1)|kt ui|kt serve/)
    for (const file of release.files) {
      assert.equal(app.split(`href="${file.url}"`).length, 2, file.name)
      assert.ok(page.includes(file.sha256), file.name)
    }
    assert.ok(page.includes(release.android.url))
    assert.ok(page.includes(release.image))
    for (const [product, part] of [['terminal', terminal], ['app', app]]) assert.equal(part.includes('class="small later"'), later.includes(product), `${code} ${product}`)
  }
})

test('the front page begins with both ways to install, apart, and everything on it can be read without its script', async () => {
  for (const code of LANGUAGES) {
    const page = (await read(`${code}.html`)).replace(/<script\b.*?<\/script>/gs, '')
    const terminal = page.slice(page.indexOf('id="start-terminal"'), page.indexOf('id="start-app"'))
    const app = page.slice(page.indexOf('id="start-app"'), page.indexOf('id="start-phone"'))
    const phone = page.slice(page.indexOf('id="start-phone"'), page.indexOf('class="graph'))
    assert.ok(page.indexOf('<h1') < page.indexOf('id="start"') && page.indexOf('id="start-phone"') < page.indexOf('id="stage"'))
    assert.match(terminal, /install\.ps1 \| iex.*install\.sh \| sh/s)
    assert.doesNotMatch(terminal, /#app/)
    assert.doesNotMatch(terminal, /releases\/download/)
    assert.doesNotMatch(app, /install\.(?:sh|ps1)|kt ui|kt serve/)
    assert.doesNotMatch(phone, /install\.(?:sh|ps1)|\.(?:exe|msi|dmg)/)
    const offers = (system) => app.slice(app.indexOf(`<div data-on="${system}">`)).split('</div>')[0]
    for (const [system, kinds] of [['windows', ['exe', 'msi']], ['macos', ['dmg']], ['linux', ['appimage-x64', 'deb-x64', 'rpm-x64']]]) {
      const urls = [...offers(system).matchAll(/<a class="button main get" href="([^"]+)"/g)].map((match) => match[1])
      const waits = system === 'macos' && later.includes('app')
      assert.deepEqual(urls, waits ? [] : kinds.map((kind) => release.files.find((file) => file.kind === kind).url), `${code} ${system}`)
    }
    for (const [product, part] of [['terminal', terminal], ['app', app]]) assert.equal(part.includes('class="small later"'), later.includes(product), `${code} ${product}`)
    assert.doesNotMatch(app.slice(app.indexOf('<div data-on="any">')), /releases\/download/)
    const stage = page.slice(page.indexOf('id="stage"'), page.indexOf('class="under"'))
    assert.equal(stage.match(/<img [^>]*fetchpriority="high"/g).length, 3)
    assert.equal(page.split('data-creature=').length - 1, Object.keys(family).length)
  }
})

test('the front page shows KT in the language of the page, light and dark, and fetches no such picture before it is near', async () => {
  const counts = []
  for (const code of LANGUAGES) {
    const page = await read(`${code}.html`)
    const shots = [...page.matchAll(/<picture class="when-(light|dark)">(.*?)<\/picture>/gs)]
    counts.push(shots.length)
    const seen = new Set()
    for (const [, theme, html] of shots) {
      assert.match(html, /<img [^>]*width="\d+" height="\d+" alt="[^"]+" loading="lazy"/)
      for (const [, name] of html.matchAll(/ (?:src|srcset)="\/([^"]+)"/g)) {
        assert.ok(files.has(name) && name.includes(`-${theme}`), name)
        seen.add(name)
      }
    }
    for (const other of LANGUAGES.filter((one) => one !== code)) for (const name of seen) assert.ok(!(await read(`${other}.html`)).includes(name), `${other} shows a picture of ${code}: ${name}`)
    assert.equal(page.slice(page.indexOf('<section class="inside"')).split('</section>')[0].split(`href="/${code}/docs/whats-in-kt#`).length - 1, 17)
  }
  assert.deepEqual(counts, [20, 20, 20])
})

test('a package manager shows below its own product and system, folded, and not before it has the package', async () => {
  const code = 'en'
  const list = [
    { product: 'app', system: 'windows', name: 'winget', line: 'winget install A' },
    { product: 'app', system: 'linux', name: 'apt', first: 'echo "a" | sudo tee b && sudo apt update', line: 'sudo apt install A' },
    { product: 'terminal', system: 'linux', name: 'apt', first: 'echo "a" | sudo tee b && sudo apt update', line: 'sudo apt install T' },
    { product: 'terminal', system: 'linux', name: 'dnf', line: 'sudo dnf install T' },
  ]
  const shown = (packaged) => {
    const page = install(wordsFor(code), code, packaged)
    const [terminal, app] = page.slice(page.indexOf('id="start-terminal"')).split('id="start-app"')
    const at = (part, system) => part.split(`<div data-on="${system}">`).slice(1).map((rest) => rest.split('</div>')[0]).join('')
    return { terminal: (system) => at(terminal, system), app: (system) => at(app, system) }
  }
  const none = shown([])
  for (const system of ['windows', 'macos', 'linux']) assert.doesNotMatch(none.terminal(system) + none.app(system), /<details/)
  const some = shown(list)
  assert.match(some.app('windows'), /<details[^>]*>.*winget install A/)
  assert.match(some.app('linux'), /echo &quot;a&quot; \| sudo tee b &amp;&amp; sudo apt update.*sudo apt install A/)
  assert.doesNotMatch(some.app('linux'), /install T/)
  assert.match(some.terminal('linux'), /With apt or dnf.*sudo apt install T.*sudo dnf install T/)
  // Only where a source was added do updates come with those of the system.
  assert.match(some.app('linux'), /own updates/)
  assert.doesNotMatch(some.app('windows'), /own updates/)
  assert.doesNotMatch(some.terminal('macos') + some.app('macos') + some.terminal('windows'), /<details/)
})

test('no page of ours offers winget before Microsoft has accepted the packages, and Windows has its own ways', async () => {
  for (const code of LANGUAGES) {
    for (const name of [`${code}.html`, `${code}/download.html`]) {
      const page = await read(name)
      assert.doesNotMatch(page, /winget/, name)
      assert.match(page, /install\.ps1/, name)
      assert.match(page, /href="[^"]+\.exe"/, name)
    }
  }
})

test('every sentence of the story and of the replays stays long enough to read, and nothing else happens meanwhile', async () => {
  const onPage = async (name) => JSON.parse(pick(await read(name), /id="page-data">([\s\S]*?)<\/script>/))
  const dataOf = async (code) => {
    const [front, page] = [await onPage(`${code}.html`), await onPage(`${code}/examples.html`)]
    return { ...front, teams: page.teams, words: { ...front.words, ...page.words } }
  }
  const first = JSON.stringify(await dataOf('en'))
  globalThis.document = { getElementById: () => ({ textContent: first }), addEventListener() {} }
  const { pageData, t } = await import('../src/client/data.js')
  const { replay } = await import('../src/client/examples/team.js')
  const { story } = await import('../src/client/home/story.js')
  const { World } = await import('../src/graph/world.js')
  const seconds = (text) => (text.match(/[\u4e00-\u9fff]/g)?.length ?? 0) / 5 + (text.replace(/[\u4e00-\u9fff]/g, ' ').match(/\S*[A-Za-z]\S*/g)?.length ?? 0) / 3
  /** Runs a scene against a world that only notes when something is said, and when anything else is done. */
  const notes = (scene) => {
    const nodes = new Map()
    const list = []
    let now = 0
    const world = new Proxy({ w: 1200, nodes, edges: new Map() }, {
      get: (own, name) => own[name] ?? ((...args) => {
        assert.ok(name in World.prototype, String(name))
        if (name === 'creature') nodes.set(args[0], { at: args[1] })
        list.push({ name, args, now })
      }),
    })
    for (const [time, act] of scene.steps) {
      now = time
      act(world)
    }
    return list
  }
  for (const code of LANGUAGES) {
    Object.assign(pageData, await dataOf(code))
    const recorded = Object.keys(pageData.teams).filter((key) => pageData.teams[key].tape.length)
    const scenes = [...story(false, t), ...story(true, t), ...recorded.flatMap(replay)]
    let said = 0
    for (const scene of scenes) {
      const list = notes(scene)
      list.forEach(({ name, args, now }, i) => {
        if (name !== 'say') return
        const next = list.slice(i + 1).find((entry) => entry.now > now) ?? { name: 'end', now: scene.length }
        assert.ok(['hush', 'end'].includes(next.name), `${code} ${scene.name}: ${next.name} during "${args[1]}"`)
        assert.ok(next.now - now >= seconds(args[1]) + 1.9, `${code} ${scene.name}: "${args[1]}"`)
        said += 1
      })
    }
    assert.ok(said > 30, `${code}: ${said}`)
    for (const scene of scenes) assert.ok(scene.length <= (scene.name in pageData.teams ? 60 : 17), `${code} ${scene.name}: ${scene.length}`)
    for (const tall of [false, true]) assert.ok(story(tall, t).reduce((sum, scene) => sum + scene.length, 0) <= 70, code)
  }
  delete globalThis.document
})

test('a replay shows only what was recorded, in the recorded order', () => {
  const step = ([kind, who, what]) => (['say', 'ask', 'timer'].includes(kind) ? [kind, who] : [kind, who, what]).join(' ')
  for (const [key, languages] of Object.entries(recordings)) {
    for (const [code, tape] of Object.entries(languages)) {
      const recorded = tape.map(([, ...event]) => step(event))
      let at = 0
      const steps = replayOf(key, code).filter(([kind]) => !['me', 'on', 'off'].includes(kind))
      assert.ok(steps.length >= 4, key)
      for (const event of steps) {
        at = recorded.indexOf(step(event), at) + 1
        assert.ok(at > 0, `${key} ${code}: ${event.join(' ')}`)
      }
    }
  }
})

test('the examples can be read and started without a script, and the front page leads to each of them', async () => {
  for (const code of LANGUAGES) {
    const [front, page] = (await Promise.all([read(`${code}.html`), read(`${code}/examples.html`)])).map((html) => html.replace(/<script\b.*?<\/script>/gs, ''))
    for (const [key, { cmd, src, solo, who, rows }] of Object.entries(teams)) {
      const part = page.slice(page.indexOf(`<section class="example${solo ? ' solo' : ''}" id="${key}"`)).split('</section>')[0]
      assert.ok(part.includes(cmd) && part.includes(`href="${src}"`), key)
      assert.deepEqual([...part.matchAll(/<dt>([^<]+)/g)].map((match) => match[1]).sort(), (solo ? rows : who).map(({ id }) => id).sort(), key)
      if (src.includes('/examples/terrariums/')) {
        const file = await fs.readFile(new URL(`../../examples/terrariums/${key}/terrarium.yaml`, import.meta.url), 'utf8')
        const shown = pick(part, /<details class="recipe">.*?<code>(.*?)<\/code>/s).replace(/<[^>]+>/g, '').replace(/&quot;/g, '"').replace(/&lt;/g, '<').replace(/&amp;/g, '&')
        assert.ok(shown.startsWith('terrarium:') && file.endsWith(`\n${shown}\n`), key)
      } else assert.doesNotMatch(part, /base_config|output_wiring|\.yaml/)
    }
    const linked = [...front.matchAll(new RegExp(`href="/${code}/examples#([^"]+)"`, 'g'))].map((match) => match[1])
    assert.ok(linked.length > 5 && linked.every((key) => key in teams), linked.join())
    assert.equal(page.split('<details class="said">').length - 1, 6)
    assert.ok(page.includes(`href="/${code}/examples/session"`))
    assert.deepEqual([...pick(page, /<nav class="contents"[^>]*>(.*?)<\/nav>/s).matchAll(/href="#([^"]+)"/g)].map((match) => match[1]), Object.keys(teams))
  }
})

test('in the family tree each creature says what is its own', async () => {
  const page = await read('en.html')
  const sheet = (name) => page.slice(page.indexOf(`data-creature="${name}"`)).split('</li>')[0]
  const own = (name) => [...sheet(name).matchAll(/<div class="own"><dt><svg.*?<\/svg>([^<]+)/g)].map((match) => match[1])
  assert.deepEqual(own('general'), [])
  assert.deepEqual(own('swe'), ['prompt', 'model and effort'])
  assert.deepEqual(own('my-swe'), ['18 tools'])
  assert.equal(sheet('root').split('<dd>dropped').length - 1, 2)
})

test('the session page has the seven moments, with screens in both themes', async () => {
  for (const code of LANGUAGES) {
    const page = await read(`${code}/examples/session.html`)
    assert.equal(page.split('<article data-states=').length - 1, 7)
    for (const name of ['graph', 'graph-phone', 'code', 'files', 'gate', 'gate-tablet', 'gate-phone', 'chat', 'canvas']) for (const theme of ['light', 'dark']) {
      const address = pick(page, new RegExp(`class="when-${theme}" src="/([^"]*/${name}-${theme}[^"]*)"`))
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

test('the front page shows a piece of code, how long it is and what it prints, and leads to the site for developers', async () => {
  const text = (html) => html.replace(/<[^>]+>/g, '').replaceAll('&quot;', '"')
  const source = (await fs.readFile(path.join(site, 'src/snippets/ask.py'), 'utf8')).replaceAll('\r\n', '\n').trim()
  const lines = source.split('\n').filter((line) => line.trim()).length
  const moved = (await read('_redirects')).split('\n')
  for (const code of LANGUAGES) {
    const page = await read(`${code}.html`)
    const part = page.slice(page.indexOf('<section class="dev"')).split('</section>')[0]
    const framework = `https://karyo.kohaku-lab.org/${code}/terrarium`
    assert.ok(part.includes(`class="button main" href="${framework}"`))
    assert.equal(part.split(`<li><a href="${framework}#`).length - 1, 4)
    assert.equal(text(pick(part, /<pre class="source"[^>]*>(.*?)<\/pre>/s)), source)
    assert.ok(text(part).includes(printed.ask.trim()))
    assert.match(pick(part, /<p class="lead">(.*?)<\/p>/s), new RegExp(`\\b${lines}\\b`))
    assert.ok(moved.some((line) => line.startsWith(`/${code}/build ${framework} `)), code)
  }
})

test('every entry of the menu is a page or the site for developers, in the bar and at the end of a page, and the present one is marked', async () => {
  const entries = (html, from) => [...pick(html, from).matchAll(/<a href="([^"]+)"(?: aria-current="(\w+)")?>/g)].map(([, address, mark]) => [address, mark])
  const bars = { top: /<nav class="top-nav"[^>]*>(.*?)<\/nav>/s, phone: /<nav id="site-menu"[^>]*>(.*?)<\/nav>/s, foot: /<footer class="foot"><nav[^>]*>(.*?)<\/nav>/s }
  for (const code of LANGUAGES) {
    for (const [name, marked] of [['', null], ['/examples', 'page'], ['/examples/session', 'true'], ['/download', 'page']]) {
      const html = await read(`${code}${name}.html`)
      for (const [bar, from] of Object.entries(bars)) {
        const list = entries(html, from)
        const own = (page) => `/${code}/${page}`
        const pages = [`/${NEWS.codes.includes(code) ? code : 'zh-TW'}${NEWS.page}`, own('examples'), `https://karyo.kohaku-lab.org/${code}/terrarium`, own('download'), own('docs')]
        assert.deepEqual(list.map(([address]) => address), [...pages, 'https://github.com/Kohaku-Lab/KohakuTerrarium'], `${code}${name} ${bar}`)
        for (const [address] of list.filter(([address]) => address.startsWith('/'))) assert.ok(files.has(`${address.slice(1)}.html`), address)
        const mark = bar === 'foot' && marked === 'true' ? null : marked
        assert.deepEqual(list.filter(([, state]) => state), mark ? [[`/${code}/${name.split('/')[1]}`, mark]] : [], `${code}${name} ${bar}`)
      }
    }
    assert.deepEqual(entries(await read(`${code}/docs/guides/getting-started.html`), bars.top).filter(([, state]) => state), [[`/${code}/docs`, 'page']])
  }
})

test('the website lists every page of the docs, and the settings of the docs alone hold nothing of the website', async () => {
  const listed = (items) => items.flatMap((item) => (item.items ? listed(item.items) : [item.file || item]))
  for (const code of LANGUAGES) {
    const moved = config.redirects.map(([from]) => from.replace(`/${code}/docs/`, '') + '.md')
    const here = new Set([...listed(config.locales[code].sidebar), ...moved])
    const written = (await fs.readdir(path.join(site, '../docs', code), { recursive: true })).map((name) => name.replaceAll('\\', '/')).filter((name) => name.endsWith('.md'))
    assert.deepEqual([...written, ...listed(docs.locales[code].sidebar)].filter((file) => !here.has(file)), [], code)
    assert.equal(docs.locales[code].site.nav, undefined)
  }
  assert.equal(docs.pages, undefined)
})

test('until 3.0 is released every page says so and leads to the docs of the release, and what works only then says it too', async () => {
  const pages = [...files].filter((name) => /^(?:en|zh-TW|zh-CN)(?:\/|\.html)/.test(name) && name.endsWith('.html'))
  assert.ok(pages.length > 300)
  for (const name of pages) {
    const code = name.split(/[/.]/)[0]
    const lines = [...(await read(name)).matchAll(/<p class="(?:coming|site-notice)"[^>]*>([\s\S]*?)<\/p>/g)].map((match) => match[1])
    assert.equal(lines.length, soon ? 1 : 0, name)
    if (soon) assert.ok(lines[0].includes('3.0') && lines[0].includes(`href="https://github.com/Kohaku-Lab/KohakuTerrarium/tree/v${release.version}/docs/${code}"`), name)
  }
  for (const code of LANGUAGES) {
    for (const name of [`${code}.html`, `${code}/download.html`]) {
      const folded = [...(await read(name)).matchAll(/<details class="managers"><summary>(.*?)<\/summary>/g)].map((match) => match[1])
      assert.ok(folded.length >= 4 && folded.every((summary) => summary.includes('class="soon"') === (soon || candidate)), name)
      const trials = [...(await read(name)).matchAll(/<p class="small trial">(.*?)<\/p>/g)].map((match) => match[1])
      assert.equal(trials.length, candidate ? 1 : 0, name)
      if (candidate) assert.ok(trials[0].includes(release.version) && trials[0].includes(`href="${release.stable.notes}"`), name)
    }
  }
})

test('a shared link brings a picture in the language of the page', async () => {
  const picture = async (name) => pick(await read(name), /<meta property="og:image" content="https:\/\/terrarium\.kohaku-lab\.org\/([^"]+)">/)
  for (const code of LANGUAGES) {
    const news = NEWS.codes.includes(code) ? [[`${code}${NEWS.page}.html`, 'whats-new']] : []
    for (const [page, card] of [[`${code}.html`, 'home'], [`${code}/docs.html`, 'home'], [`${code}/download.html`, 'home'], ...news]) {
      const name = await picture(page)
      assert.match(name, new RegExp(`${card}-${code}\\.png$`), page)
      const file = await fs.readFile(path.join(out, name))
      assert.deepEqual([file.readUInt32BE(16), file.readUInt32BE(20)], [1200, 630], name)
    }
  }
  assert.match(await picture('index.html'), /home-en\.png$/)
  const said = async (name) => pick(await read(name), /<meta property="og:description" content="([^"]+)">/)
  assert.equal(await said('index.html'), await said('en.html'))
})

test('a wrong address gets a page in the language it has, with a way on', async () => {
  for (const code of LANGUAGES) {
    const page = await read(`${code}/404.html`)
    assert.match(page, /<meta name="robots" content="noindex">/)
    assert.ok(page.includes(`<html lang="${code}">`) && page.includes(`class="button main" href="/${code}"`), code)
  }
  assert.doesNotMatch(await read('sitemap.xml'), /404/)
})

test('the story of 3.0 has all its pictures and both views, and every other language leads to it', async () => {
  const rules = (await read('_redirects')).split('\n')
  for (const code of LANGUAGES) if (!NEWS.codes.includes(code)) assert.ok(rules.includes(`/${code}${NEWS.page} /zh-TW${NEWS.page} 302`), code)
  for (const from of ['/whats-new', NEWS.page]) assert.ok(rules.includes(`${from} /en${NEWS.page} 302`), `${from} without a language`)
  for (const code of NEWS.codes) {
    const page = await read(`${code}${NEWS.page}.html`)
    assert.doesNotMatch(page, /\{\{|whats-new-pictures/)
    const pictures = [...page.matchAll(/ (?:src|data-play)="\/([^"]+\.webp)"/g)].map((match) => match[1])
    assert.ok(pictures.length > 300 && pictures.every((name) => files.has(name)), pictures.find((name) => !files.has(name)))
    assert.equal(page.split('<div class="page"').length - 1, 2)
    assert.equal(page.includes('class="until"'), soon || candidate)
    const source = await fs.readFile(path.join(site, `src/story/${code}.html`), 'utf8')
    for (const [, id] of source.matchAll(/<!--from-->(?:(?!<!--\/from-->).)*? id="([\w-]+)"/gs)) assert.equal(page.includes(`id="${id}"`), !(soon || candidate), id)
  }
})

test('every page of the site links its own styles, after those it shares', async () => {
  const OWN = { 'en.html': '.install h2', 'en/examples.html': '.facts', 'en/examples/session.html': '#timeline', 'en/download.html': '.ways' }
  for (const [name, rule] of [['en.html', '.figure'], ['en.html', '.water'], ['en/examples/session.html', '.figure'], ['en/examples/session.html', '.tty'], ['en/examples.html', '.figure'], ['en/examples.html', '.facts'], ['en.html', '.source'], ['en/download.html', '.ways']]) {
    const styles = [...(await read(name)).matchAll(/<link rel="stylesheet" href="\/([^"]+)"/g)].map((match) => match[1])
    const css = (await Promise.all(styles.map(read))).join('')
    assert.ok(css.includes(rule), `${name} ${rule}`)
    assert.ok(css.indexOf('.site h2') > 0 && css.indexOf('.site h2') < css.indexOf(OWN[name]), `${name}: its own styles come after the shared ones`)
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

test('the short addresses of the installers lead to the copy on this site, for who does not reach GitHub', async () => {
  const rules = await read('_redirects')
  for (const name of ['install.sh', 'install.ps1']) {
    assert.match(rules, new RegExp(`^/${name.replace('.', '\\.')} /get/releases/${candidate ? 'beta' : 'stable'}/${name.replace('.', '\\.')} 302$`, 'm'))
  }
})

test('apt and dnf are led to the index and the release, in the order of the package repository and never for good', async () => {
  const wanted = (await fs.readFile(path.join(site, '../packaging/linux/repository/redirects.txt'), 'utf8')).trim().split(/\r?\n/)
  const rules = (await read('_redirects')).trim().split('\n')
  assert.deepEqual(rules.filter((rule) => /^\/(apt|rpm)\//.test(rule)), wanted)
  assert.ok(wanted.every((rule) => rule.endsWith(' 302')))
})

test('a visitor gets the ways to install of their own system', () => {
  const linux = 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/143.0.0.0 Safari/537.36'
  const mac = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 Version/18.0 Safari/605.1.15'
  const windows = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) Chrome/143.0.0.0'
  const table = [
    ['a phone with Android', 'Mozilla/5.0 (Linux; Android 10; K) Chrome/143.0.0.0 Mobile Safari/537.36', true, true, 'android'],
    ['the same phone that asks for the desktop site', linux, true, true, 'android'],
    ['Linux', linux, false, false, 'linux'],
    ['a Linux laptop with a touch screen', linux, true, false, 'linux'],
    ['an iPhone', 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) Version/18.0 Mobile Safari/604.1', true, true, 'ios'],
    ['an iPad, or an iPhone that asks for the desktop site', mac, true, true, 'ios'],
    ['a Mac', mac, false, false, 'macos'],
    ['Windows', windows, false, false, 'windows'],
    ['a tablet with Windows', windows, true, true, 'windows'],
    ['a system without a download', 'Mozilla/5.0 (X11; CrOS x86_64 14541.0.0) Chrome/143.0.0.0', false, false, ''],
  ]
  assert.deepEqual(table.map(([name, agent, touch, finger]) => [name, systemOf({ agent, touch, finger })]), table.map(([name, , , , system]) => [name, system]))
})

test('every row of words has English, zh-TW and zh-CN, in this order', async () => {
  const odd = []
  for (const name of await fs.readdir(path.join(site, 'src/words'))) odd.push(...strangers(await import(new URL(`../src/words/${name}`, import.meta.url)), name))
  assert.deepEqual(odd, [['menu.mjs default menu.new.other', '中文']])
})
