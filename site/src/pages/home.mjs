import family from '../data/family.mjs'
import printed from '../data/printed.json' with { type: 'json' }
import { TALL, WIDE } from '../client/home/places.mjs'
import { animal, EVERY, figure, looksOf } from '../figures/pictures.mjs'
import { gem, originOf } from '../figures/gems.mjs'
import teams from '../data/teams.json' with { type: 'json' }
import { plain, wordList, wordsFor } from '../words/index.mjs'
import { FRAMEWORK, news } from '../menu.mjs'
import { data, escape, foot } from './bits.mjs'
import { connected, inside, looks } from './home/looks.mjs'
import { kept } from './home/views.mjs'
import { install } from './install.mjs'
import { read, source } from './source.mjs'

/** The lines of the piece of code. */
const asking = read('ask.py').split('\n').filter((line) => line.trim()).length
const SCENES = ['work', 'spawn', 'leave', 'join', 'part']
const KEY = ['idle', 'working', 'waiting', 'axolotl', 'fish', 'channel', 'wire', 'jar']
const STATES = ['idle', 'working', 'waiting']
/** What the site for developers has code for, and the place on its page. */
const STARTS = { tool: 'three', plugin: 'plugin', later: 'later', service: 'serve' }
const ORGANS = ['prompt', 'model', 'tools', 'triggers', 'subagents']
const ORIGINS = { own: 'fam.own', both: 'fam.both', kept: 'fam.from', gone: 'fam.dropped' }
const PACKAGES = [
  ['kt-voice-input', 'https://github.com/Koishi-Star/kt-voice-input', 'more.voice'],
  ['kt-claude-code', 'https://github.com/Kohaku-Lab/kt-claude-code', 'more.cc'],
]

/** The small picture in front of an entry of the legend. */
function sign(name, asset) {
  if (STATES.includes(name)) return `<i class="dot-state" data-state="${name}"></i>`
  return ['axolotl', 'fish'].includes(name) ? animal(asset, name, name === 'fish' ? 18 : 22) : `<i class="k-${name}"></i>`
}

/** The creatures of the first scene where the graph puts them, until its script has loaded. */
function waiting(t, asset) {
  const at = (name, places, axis) => places.alone[name][axis]
  const creatures = ['root', 'swe', 'reviewer'].map((name) => `<div class="w-name" data-state="idle" style="--x:${at(name, WIDE, 0)};--y:${at(name, WIDE, 1)};--tx:${at(name, TALL, 0)};--ty:${at(name, TALL, 1)}">${figure(asset, name, { first: true })}<span class="stand"><span><b>${name}</b><small><i class="dot-state"></i><span>${t('state.idle')}</span></small></span></span></div>`)
  return `<div class="before" aria-hidden="true">${creatures.join('')}</div>`
}

function hero(t, code, asset) {
  return `<section class="hero" aria-labelledby="hero-h">
<header><h1 id="hero-h"><span>${t('home.h1.a')}</span>${code === 'en' ? ' ' : ''}<span>${t('home.h1.b')}</span></h1>
<p>${t('home.lead')}</p><p class="news"><a href="${news(code).href}">${t(news(code).other ? 'home.news.other' : 'home.news')}</a></p></header>
${install(t, code)}
<div class="stage" id="stage" role="group" aria-label="${plain(t('home.stage'))}">${waiting(t, asset)}</div>
<div class="under"><div id="scenes" hidden></div>
<div id="toy" hidden><button type="button" class="button" data-play></button><button type="button" class="button" data-on>${t('toy.on')}</button><button type="button" class="button" data-off>${t('toy.off')}</button><button type="button" class="button" data-add>${t('toy.add')}</button><button type="button" class="button" data-spawn disabled>${t('toy.spawn')}</button><p data-say aria-live="polite"></p></div>
<noscript><p>${t('home.nojs')}</p><ol>${SCENES.map((name) => `<li>${t(`scene.${name}`)}</li>`).join('')}</ol></noscript></div>
<ul class="key" id="key" aria-label="${plain(t('key.h'))}">${KEY.map((name) => `<li data-key="${name}">${sign(name, asset)}${t(`key.${name}`)}</li>`).join('')}</ul>
</section>`
}

/** The examples that the front page shows; all of them are on their own page. */
const SHOWN = ['living_graph', 'swe_team', 'another_machine', 'general', 'web_tester', 'qq']

/** What creatures do without you: the examples in short, each leading to its own place on their page. */
function shelf(t, code) {
  const items = SHOWN.map((key) => `<li data-team="${key}"><h3><a href="/${code}/examples#${key}">${t(`shelf.${key}`)}</a></h3><p>${t(`shelf.${key}.p`)}</p></li>`)
  return `<section class="shelf" id="shelf" aria-labelledby="shelf-h"><p class="theme">${t('theme.a')}${code === 'en' ? ' ' : ''}<b>${t('theme.b')}</b></p><h2 id="shelf-h">${t('shelf.h')}</h2><p class="lead">${t('shelf.p')}</p>
<ul class="teams">${items.join('\n')}</ul><p class="also">${t('shelf.gems')}</p><p class="onward"><a class="button main" href="/${code}/examples">${t('shelf.all')}</a></p></section>`
}

/** One part of a creature with its gem, and where it comes from. */
function organ(name, creature, t) {
  const { base, parts } = creature
  const origin = originOf(name, creature)
  const whose = !base ? '' : t(name === 'prompt' && origin === 'own' ? 'fam.both' : ORIGINS[origin], { base })
  return `<div${['own', 'both'].includes(origin) ? ' class="own"' : ''}><dt>${gem(name, origin)}${t(`fam.${name}`, { n: parts[name] })}</dt><dd>${whose}</dd></div>`
}

/** How a new creature comes from one that exists. */
function tree(t) {
  const sheets = Object.entries(family).map(([name, creature]) => `<li data-creature="${name}"><h4>${name}</h4><p>${t(`fam.${name}`)}</p>
<dl>${ORGANS.map((part) => organ(part, creature, t)).join('')}</dl></li>`)
  return `<div class="family"><h3>${t('fam.h')}</h3><p>${t('fam.p')}</p>
<div class="kin" id="family"><ul class="sheets">${sheets.join('\n')}</ul></div><p class="small">${t('fam.note')}</p></div>`
}

/** For developers: a first piece of code, the way to their own site, and how creatures evolve. */
function developers(t, code) {
  const all = FRAMEWORK.replace('{locale}', code)
  const jobs = Object.entries(STARTS).map(([name, place]) => `<li><a href="${all}#${place}">${t(`dev.${name}`)}</a></li>`)
  return `<section class="dev" aria-labelledby="dev-h"><div class="first"><div><h2 id="dev-h">${t('dev.h')}</h2><p class="lead">${t('dev.p', { n: asking })}</p><h3>${t('dev.more')}</h3><ul>${jobs.join('')}</ul><p class="onward"><a class="button main" href="${all}">${t('dev.all')}</a></p></div>
<div>${source(read('ask.py').trimEnd(), plain(t('dev.code')))}<div class="printed"><h3>${t('dev.out')}</h3><pre tabindex="0">${escape(printed.ask.trim())}</pre></div></div></div>
${tree(t)}</section>`
}

const more = (t) => `<section class="more" aria-labelledby="more-h"><h2 id="more-h">${t('more.h')}</h2><div><p>${t('more.p')}</p>
<dl>${PACKAGES.map(([name, address, key]) => `<div><dt><a href="${address}">${name}</a></dt><dd>${t(key)}</dd></div>`).join('')}</dl></div></section>`

const why = (t) => `<section class="why" aria-labelledby="why-h"><h2 id="why-h">${t('why.h')}</h2><ul>${[1, 2, 3, 4].map((n) => `<li>${t(`why.${n}`)}</li>`).join('')}</ul></section>`

const next = (t) => `<section class="next" aria-labelledby="next-h"><h2 id="next-h">${t('next.h')}</h2><ul>${['install', 'start', 'creature', 'team', 'code', 'talk'].map((name) => `<li>${t(`next.${name}`)}<p>${t(`next.${name}.p`)}</p></li>`).join('')}</ul></section>`

/** The front page in one language: the ways in, the living graph, KT in pictures and by its areas, what creatures do on their own, what KT works with, how one keeps them, and a section for developers. */
export function home({ code, asset }) {
  const t = wordsFor(code)
  const page = { asset, code, t }
  const known = {
    words: wordList(code, ['here', 'state', 'group', 'you', 'scene', 'say', 'toy', 'play']),
    teams: Object.fromEntries(SHOWN.map((key) => [key, { who: teams[key].who, rows: teams[key].rows, machines: teams[key].machines }])),
    looks: looksOf(asset, EVERY),
  }
  const html = `<div class="site front">${hero(t, code, asset)}${looks(page)}${inside(page)}${shelf(t, code)}${connected(page)}${kept(t, code, asset)}${why(t)}${more(t)}${developers(t, code)}${next(t)}${foot(t, code)}${data(known)}</div>`
  return { route: '', title: plain(t('home.title')), description: plain(t('home.lead')), html, script: './client/home.js' }
}
