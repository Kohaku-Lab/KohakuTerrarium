import recordings from '../data/recordings.json' with { type: 'json' }
import screens from '../data/terminal.json' with { type: 'json' }
import { plain, wordList, wordsFor } from '../words/index.mjs'
import { CAST } from '../figures/cast.mjs'
import { figure, looksOf } from '../figures/pictures.mjs'
import { command, data, escape, foot } from './bits.mjs'
import { scenesOf } from './screens/scene.mjs'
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
/** The page with one session, in one language: the timeline, then seven recorded moments on every screen. */
export function session({ code, asset }) {
  const t = wordsFor(code)
  const gap = code === 'en' ? ' ' : ''
  const scene = scenesOf({ folder: 'session', asset, code, t })
  /** One moment in the browser of a computer and of a tablet, with the middle of what matters on each, and of a phone. */
  const each = (name, [at, middle], computer = {}, tablet = {}, phone = tablet) => scene(name, { computer: { alt: `alt.${name}`, at, ...computer }, tablet: { alt: `alt.${name}`, at: middle, ...tablet }, phone: { alt: `alt.${name}-phone`, ...phone } })
  const screen = (name) => {
    const label = plain(t(`alt.tty.${name}`))
    return terminal(screens[`${name}.${code}`], label, 'wide') + terminal(screens[`${name}-n.${code}`], label, 'slim')
  }
  const review = recordings.swe_team[code].find(([, kind, , channel]) => kind === 'send' && channel === 'feedback')
  const parts = [
    `${command('kt-ui --daemon @kt-biome/terrariums/swe_team', t)}${screen('ask')}`,
    each('graph', [0.3, 0.55], { size: [1360, 700], says: t('ses.2.c') }, { says: t('ses.2.c') }),
    `<div class="review"><blockquote><b>reviewer</b> <code>#feedback</code><p>${escape(review[4])}</p></blockquote>${each('workspace', [0.38, 0.45], { says: t('ses.3.c') }, { alt: 'alt.workspace-tablet', says: t('ses.3.d') }, { says: t('ses.3.d') })}</div>`,
    scene('gate', {
      computer: { alt: 'alt.gate', at: 0.17, says: t('ses.4.c') },
      tablet: { alt: 'alt.gate-tablet', at: 0.45, says: t('ses.4.d') },
      phone: { alt: 'alt.gate-phone', says: t('ses.4.a') },
      terminal: { html: terminal(screens[`gate.${code}`], plain(t('ses.4.b'))), says: t('ses.4.b') },
    }, { first: 'phone' }),
    each('chat', [0.4, 0.45]),
    `${command('kt-ui resume --last', t)}${screen('back')}`,
    each('canvas', [0.75, 0.45]),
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
