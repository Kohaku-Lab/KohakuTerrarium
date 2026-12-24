import recordings from '../data/recordings.json' with { type: 'json' }
import screens from '../data/terminal.json' with { type: 'json' }
import { plain, wordList, wordsFor } from '../words/index.mjs'
import { CAST } from '../figures/cast.mjs'
import { figure, looksOf } from '../figures/pictures.mjs'
import { command, data, escape, foot } from './bits.mjs'
import { terminal } from './terminal.mjs'

const TEAM = ['root', 'swe', 'reviewer']
/** The second team of the timeline. */
const GUESTS = ['researcher', 'critic']
/** The states of the three creatures at each moment, in the order of `TEAM`. */
const MOMENTS = [
  ['0 s', 'working idle idle'],
  ['+3 s', 'idle working idle'],
  ['+10 s', 'idle working working'],
  ['+13 s', 'idle waiting idle'],
  ['+30 s', 'working idle working'],
  ['', 'idle idle idle'],
  ['', 'idle idle idle'],
]
/** The page with one session, in one language: the timeline, then seven recorded moments on every screen. */
export function session({ code, asset }) {
  const t = wordsFor(code)
  const gap = code === 'en' ? ' ' : ''
  const picture = (name, width, height, className) => `<div class="shot ${className}">${['light', 'dark'].map((theme) => `<img class="when-${theme}" src="${asset(`./assets/session/${name}-${theme}-${code}.webp`)}" alt="${plain(t(`alt.${name}`))}" width="${width}" height="${height}" loading="lazy" decoding="async">`).join('')}</div>`
  /** One moment as the browser on a computer shows it, and for a narrow screen as a phone shows it. */
  const both = (name, height = 850) => picture(name, 1360, height, 'broad') + picture(`${name}-phone`, 390, 844, 'phone slim')
  const screen = (name) => {
    const label = plain(t(`alt.tty.${name}`))
    return terminal(screens[`${name}.${code}`], label, 'wide') + terminal(screens[`${name}-n.${code}`], label, 'slim')
  }
  const review = recordings.swe_team[code].find(([, kind, , channel]) => kind === 'send' && channel === 'feedback')
  const parts = [
    `${command('kt-ui --daemon @kt-biome/terrariums/swe_team', t)}${screen('ask')}`,
    `<figure>${both('graph', 700)}<figcaption>${t('ses.2.c')}</figcaption></figure>`,
    `<div class="review"><blockquote><b>reviewer</b> <code>#feedback</code><p>${escape(review[4])}</p></blockquote><figure>${both('workspace')}<figcaption class="wide">${t('ses.3.c')}</figcaption><figcaption class="slim">${t('ses.3.d')}</figcaption></figure></div>`,
    `<div class="pair"><figure>${picture('gate', 390, 844, 'phone')}<figcaption>${t('ses.4.a')}</figcaption></figure><figure>${terminal(screens[`gate.${code}`], plain(t('ses.4.b')))}<figcaption>${t('ses.4.b')}</figcaption></figure></div>`,
    `<figure>${both('chat')}</figure>`,
    `${command('kt-ui resume --last', t)}${screen('back')}`,
    `<figure>${both('canvas')}</figure>`,
  ]
  const moments = MOMENTS.map(([time, states], i) => `<article data-states="${states}"><header><time>${time || t('ses.later')}</time><h3>${t(`ses.${i + 1}`)}</h3><p>${t(`ses.${i + 1}.p`)}</p></header>${parts[i]}</article>`)

  const html = `<div class="site session">
<header class="opening"><p class="up"><a href="/${code}/examples">${t('menu.examples')}</a></p><h1>${t('ses.title')}</h1><p class="lead">${t('ses.lead')}${gap}<span id="scrub" hidden>${t('ses.scrub')}</span></p><button type="button" class="button" id="play" hidden></button></header>
<div id="timeline" role="img" aria-label="${plain(t('ses.stage'))}"></div>
<section class="follow" aria-labelledby="follow-h"><header><h2 id="follow-h"><span>${t('ses.h.a')}</span>${gap}<span>${t('ses.h.b')}</span></h2><p class="lead">${t('ses.p')}</p></header>
<div class="walk"><div class="now" id="now" aria-hidden="true" hidden><b></b><ul>${TEAM.map((name) => `<li>${figure(asset, name, { size: 96 })}<span class="stand"><span><b>${name}</b><small><i class="dot-state"></i><span></span></small></span></span></li>`).join('')}</ul></div><div class="moments">${moments.join('\n')}
<p class="small">${t('ses.note')}</p><p class="on">${t('ses.back')} ${t('ses.get')}</p></div></div></section>
${foot(t, code)}${data({ words: wordList(code, ['state', 'group', 'mark', 'play']), looks: looksOf(asset, [...TEAM, ...GUESTS].map((name) => CAST[name])) })}</div>`
  return { route: '/examples/session', title: plain(t('ses.title')), description: plain(t('ses.p')), html, script: './client/session.js' }
}
