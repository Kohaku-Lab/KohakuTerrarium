import recordings from '../data/recordings.json' with { type: 'json' }
import screens from '../data/terminal.json' with { type: 'json' }
import { plain, wordList, wordsFor } from '../words/index.mjs'
import { CAST } from '../figures/cast.mjs'
import { figure, looksOf } from '../figures/pictures.mjs'
import { command, data, escape, foot } from './bits.mjs'
import { spotsOf } from './screens/spot.mjs'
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
  ['+49 s', 'working idle working'],
  ['', 'idle idle idle'],
  ['', 'idle idle idle'],
]
/** The page with one session, in one language: the timeline, then seven recorded moments: what happens in words, and the place in KT where it does. */
export function session({ code, asset }) {
  const t = wordsFor(code)
  const gap = code === 'en' ? ' ' : ''
  const { cut, spot, devices } = spotsOf({ asset, code, t })
  /** Some lines of a recorded terminal. */
  const lines = (name, from, to) => {
    const { cols, cells } = screens[`${name}.${code}`]
    return terminal({ cols, cells: cells.slice(from, to) }, plain(t(`alt.tty.${name.split('-')[0]}`)))
  }
  const beside = (figure) => [' class="beside"', figure]
  const review = recordings.swe_team[code].find(([, kind, , channel]) => kind === 'send' && channel === 'feedback')
  /** Of each moment: what stands below its text, the class of what holds both, and the place where it happens. */
  const parts = [
    [command('kt-ui --daemon @kt-biome/terrariums/swe_team', t), ...beside(`<figure class="spot">${lines('ask-n', 3, code === 'zh-TW' ? 6 : 7)}</figure>`)],
    ['', '', spot([['graph', 'alt.graph']], { says: t('ses.2.c'), on: 'roomy' }) + spot([['graph-phone', 'alt.graph-phone']], { says: t('ses.2.c'), on: 'tight' })],
    [`<blockquote><b>reviewer</b> <code>#feedback</code><p>${escape(review[4])}</p></blockquote>`, ...beside(spot([['code', 'alt.code']], { says: t('ses.3.c'), on: 'wide' }) + spot([['files', 'alt.files']], { says: t('ses.3.d'), on: 'narrow' }))],
    ['', '', devices({
      computer: { html: cut('gate', 'alt.gate'), says: t('ses.4.c') },
      tablet: { html: cut('gate-tablet', 'alt.gate-phone'), says: t('ses.4.d') },
      phone: { html: cut('gate-phone', 'alt.gate-phone'), says: t('ses.4.a') },
      terminal: { html: lines('gate', 21, 26), says: t('ses.4.b') },
    }, 'phone')],
    ['', ...beside(spot([['chat', 'alt.chat']]))],
    [command('kt-ui resume --last', t), ...beside(`<figure class="spot">${lines('back-n', 21, 26)}</figure>`)],
    ['', ...beside(spot([['canvas', 'alt.canvas']]))],
  ]
  const moments = MOMENTS.map(([time, states], i) => {
    const [more, holds, place] = parts[i]
    return `<article data-states="${states}"${holds}><div class="told"><header><time>${time || t('ses.later')}</time><h3>${t(`ses.${i + 1}`)}</h3><p>${t(`ses.${i + 1}.p`)}</p></header>${more}</div>${place}</article>`
  })

  const html = `<div class="site session">
<header class="opening"><p class="up"><a href="/${code}/examples">${t('menu.examples')}</a></p><h1>${t('ses.title')}</h1><p class="lead">${t('ses.lead')}${gap}<span id="scrub" hidden>${t('ses.scrub')}</span></p><button type="button" class="button" id="play" hidden></button></header>
<div id="timeline" role="img" aria-label="${plain(t('ses.stage'))}"></div>
<section class="follow" aria-labelledby="follow-h"><header><h2 id="follow-h"><span>${t('ses.h.a')}</span>${gap}<span>${t('ses.h.b')}</span></h2><p class="lead">${t('ses.p')}</p></header>
<div class="walk"><div class="now" id="now" aria-hidden="true" hidden><b></b><ul>${TEAM.map((name) => `<li>${figure(asset, name, { size: 96 })}<span class="stand"><span><b>${name}</b><small><i class="dot-state"></i><span></span></small></span></span></li>`).join('')}</ul></div><div class="moments">${moments.join('\n')}
<p class="small">${t('ses.note')}</p><p class="on">${t('ses.back')} ${t('ses.get')}</p></div></div></section>
${foot(t, code)}${data({ words: wordList(code, ['state', 'group', 'mark', 'play']), looks: looksOf(asset, [...TEAM, ...GUESTS].map((name) => CAST[name])) })}</div>`
  return { route: '/examples/session', title: plain(t('ses.title')), description: plain(t('ses.p')), html, script: './client/session.js' }
}
