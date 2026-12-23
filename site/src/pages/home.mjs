import family from '../data/family.mjs'
import recordings from '../data/recordings.json' with { type: 'json' }
import teams from '../data/teams.json' with { type: 'json' }
import { plain, wordList, wordsFor } from '../words/index.mjs'
import { INSTALL, ORDER, command, config, data, escape, foot } from './bits.mjs'
import { read } from './build/source.mjs'

/** The lines of the shortest Python piece on the build page. */
const asking = read('ask.py').split('\n').filter((line) => line.trim()).length
const SCENES = ['work', 'spawn', 'join', 'part', 'leave']
const KEY = ['idle', 'working', 'waiting', 'fish', 'channel', 'wire', 'jar']
const ORGANS = ['prompt', 'model', 'tools', 'triggers', 'subagents']
const PACKAGES = [
  ['kt-voice-input', 'https://github.com/Koishi-Star/kt-voice-input', 'more.voice'],
  ['kt-claude-code', 'https://github.com/Kohaku-Lab/kt-claude-code', 'more.cc'],
]

function hero(t, code) {
  return `<section class="hero" aria-labelledby="hero-h">
<header><h1 id="hero-h"><span>${t('home.h1.a')}</span>${code === 'en' ? ' ' : ''}<span>${t('home.h1.b')}</span></h1>
<div class="intro"><p>${t('home.lead')}</p><p class="ways-in"><a class="button main" href="#start">${t('home.terminal')}</a><a class="button" href="/${code}/download#app">${t('home.app')}</a></p></div></header>
<div class="stage" id="stage" role="group" aria-label="${plain(t('home.stage'))}"></div>
<div class="under"><div id="scenes" hidden></div>
<div id="toy" hidden><button type="button" class="button" data-on>${t('toy.on')}</button><button type="button" class="button" data-off>${t('toy.off')}</button><button type="button" class="button" data-add>${t('toy.add')}</button><button type="button" class="button" data-spawn disabled>${t('toy.spawn')}</button><p data-say aria-live="polite"></p></div>
<noscript><p>${t('home.nojs')}</p><ol>${SCENES.map((name) => `<li>${t(`scene.${name}`)}</li>`).join('')}</ol></noscript></div>
<ul class="key" id="key" aria-label="${plain(t('key.h'))}">${KEY.map((name) => `<li data-key="${name}">${t(`key.${name}`)}</li>`).join('')}</ul>
</section>`
}

function shelf(t, code) {
  const items = Object.entries(teams).map(([key, team]) => {
    const follow = key === 'swe_team' ? ` <a href="/${code}/session">${t('shelf.session')}</a>` : ''
    return `<li data-team="${key}"><h3>${t(`shelf.${key}`)}</h3><div class="about"><p>${t(`shelf.${key}.p`)}</p>${command(escape(team.cmd), t)}<p class="small"><a href="${team.src}">${t('shelf.source')}</a>${follow}</p></div></li>`
  })
  return `<section class="shelf" id="shelf" aria-labelledby="shelf-h"><h2 id="shelf-h">${t('shelf.h')}</h2><p class="lead">${t('shelf.p')}</p>
<ul class="teams">${items.join('\n')}</ul><p class="small">${t('shelf.note')}</p></section>`
}

/** What one organ of a creature stands for, and where it comes from. */
function organ(name, { base, parts, own = {} }, t) {
  const count = parts[name]
  const what = count === 0 ? t('fam.none.v') : t(`fam.${name}.v`, { n: count })
  const alone = name === 'prompt' ? false : own[name] === true || own[name] === count
  const origin = !base ? '' : own[name] ? t(alone ? 'fam.own' : 'fam.both', { base }) : t(count === 0 ? 'fam.dropped' : 'fam.from', { base })
  return `<div${own[name] ? ' class="own"' : ''}><dt>${t(`fam.${name}`)}</dt><dd>${what}</dd><dd>${origin}</dd></div>`
}

function tree(t) {
  const sheets = Object.entries(family).map(([name, creature]) => `<li data-creature="${name}"><h3>${name}</h3><p>${t(`fam.${name}`)}</p>
<dl>${ORGANS.map((part) => organ(part, creature, t)).join('')}</dl>${creature.file ? `<pre tabindex="0"><code>${config(creature.file)}</code></pre>` : ''}</li>`)
  return `<section class="family" id="evolution" aria-labelledby="fam-h"><h2 id="fam-h">${t('fam.h')}</h2><p class="lead">${t('fam.p')}</p>
<div class="kin" id="family"><ul class="sheets">${sheets.join('\n')}</ul></div><p class="small">${t('fam.note')}</p></section>`
}

const birth = (t) => `<section class="birth" aria-labelledby="birth-h"><h2 id="birth-h">${t('birth.h')}</h2><p class="lead">${t('birth.p')}</p>
<div id="birth"><div class="writing"><ol>${[1, 2, 3].map((n) => `<li>${t(`birth.${n}`)}</li>`).join('')}</ol></div></div><p class="small">${t('birth.note')}</p></section>`

const more = (t) => `<section class="more" aria-labelledby="more-h"><h2 id="more-h">${t('more.h')}</h2><div><p>${t('more.p')}</p>
<dl>${PACKAGES.map(([name, address, key]) => `<div><dt><a href="${address}">${name}</a></dt><dd>${t(key)}</dd></div>`).join('')}<div><dt>${t('more.build')}</dt><dd>${t('more.build.p', { n: asking })}</dd></div></dl></div></section>`

const reasons = (t, numbers) => `<ul>${numbers.map((n) => `<li>${t(`why.${n}`)}</li>`).join('')}</ul>`
const why = (t) => `<section class="why" aria-labelledby="why-h"><h2 id="why-h">${t('why.h')}</h2><div><h3>${t('why.yes')}</h3>${reasons(t, [1, 2, 3, 4, 5])}</div><div><h3>${t('why.no')}</h3>${reasons(t, [6, 7, 8])}<p>${t('why.more')}</p></div></section>`

/** The two products, side by side and never mixed. */
const start = (t, code) => `<section class="start" id="start" aria-labelledby="start-h"><h2 id="start-h">${t('start.h')}</h2>
<div class="ways"><section class="way" id="start-terminal"><h3>${t('term.h')}</h3><p>${t('start.term.p')}</p>
<div class="order"><div data-for="macos linux"><h4>${t('term.unix')}</h4>${command(INSTALL.unix, t)}</div><div data-for="windows"><h4>${t('term.windows')}</h4>${command(INSTALL.windows, t)}</div></div><p class="small">${t('start.term.more')}</p></section>
<section class="way" id="start-app"><h3>${t('app.h')}</h3><p>${t('start.app.p')}</p><p class="get"><a class="button main" href="/${code}/download#app">${t('home.app')}</a> <span>${t('start.app.get')}</span></p></section></div><p class="small">${t('start.phone')}</p>${ORDER}</section>`

const next = (t) => `<section class="next" aria-labelledby="next-h"><h2 id="next-h">${t('next.h')}</h2><ul>${['start', 'creature', 'team', 'build', 'code', 'talk'].map((name) => `<li>${t(`next.${name}`)}<p>${t(`next.${name}.p`)}</p></li>`).join('')}</ul></section>`

/** The front page in one language: the living graph, what to build, how creatures evolve, and the ways in. */
export function home({ code }) {
  const t = wordsFor(code)
  const known = {
    words: wordList(code, ['state', 'group', 'you', 'scene', 'say', 'toy', 'birth']),
    teams: Object.fromEntries(Object.entries(teams).map(([key, { who, rows, rec }]) => [key, { who, rows, tape: recordings[rec ?? key]?.[code] ?? [] }])),
  }
  const html = `<div class="site front">${hero(t, code)}${shelf(t, code)}${tree(t)}${birth(t)}${more(t)}${why(t)}${start(t, code)}${next(t)}${foot(t)}${data(known)}</div>`
  return { route: '', title: plain(t('home.title')), description: plain(t('home.lead')), html, script: './client/home.js' }
}
