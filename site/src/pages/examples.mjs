import { replayOf } from '../data/replays.mjs'
import { CAST } from '../figures/cast.mjs'
import { looksOf } from '../figures/pictures.mjs'
import teams from '../data/teams.json' with { type: 'json' }
import { plain, wordList, wordsFor } from '../words/index.mjs'
import { command, data, escape, foot } from './bits.mjs'

/** Those that need more than the command, which `ex.{key}.need` says. */
const NEEDS = ['web_tester', 'qq']

/** The creatures of a team, the lead first, or what a single creature is connected to. */
function cast(key, { solo, who, rows }, t) {
  const names = solo ? rows.map(({ id }) => id) : who.toSorted((a, b) => (b.lead ?? 0) - (a.lead ?? 0)).map(({ id }) => id)
  return `<div class="cast"><h3>${t(solo ? 'ex.has' : 'ex.who')}</h3><dl>${names.map((id) => `<div><dt>${id}</dt><dd>${t(`ex.${key}.${id}`)}</dd></div>`).join('')}</dl></div>`
}

/** The sentences of a replay, as text. */
function said(tape, t) {
  const lines = tape.flatMap(([kind, a, b]) => (kind === 'me' ? [[t('you'), a]] : kind === 'say' ? [[a, b]] : []))
  if (!lines.length) return ''
  const html = (text) => escape(text).replace(/`([^`]+)`/g, '<code>$1</code>')
  return `<details class="said"><summary>${t('ex.said')}</summary><ol>${lines.map(([name, text]) => `<li><b>${name}</b> ${html(text)}</li>`).join('')}</ol></details>`
}

function example([key, team], tape, t, code) {
  const session = key === 'swe_team' ? ` <a href="/${code}/examples/session">${t('shelf.session')}</a>` : ''
  const need = NEEDS.includes(key) ? `<p class="small">${t(`ex.${key}.need`)}</p>` : ''
  return `<section class="example${team.solo ? ' solo' : ''}" id="${key}" aria-labelledby="${key}-h"><header><h2 id="${key}-h">${t(`shelf.${key}`)}</h2><p class="lead">${t(`ex.${key}.p`)}</p></header>
<div class="show" data-team="${key}"><div class="stage"></div></div>
<div class="facts">${cast(key, team, t)}<div class="run"><h3>${t('ex.run')}</h3>${command(escape(team.cmd), t)}${need}<p class="links"><a href="${team.src}" aria-label="${plain(t('shelf.source'))}: ${plain(t(`shelf.${key}`))}">${t('shelf.source')}</a>${session}</p>${said(tape, t)}</div></div></section>`
}

/** The page of examples in one language: each with a large picture, who is in it, and how to start it. */
export function examples({ code, asset }) {
  const t = wordsFor(code)
  const tapes = Object.fromEntries(Object.entries(teams).map(([key, { rec }]) => [key, replayOf(rec ?? key, code)]))
  const known = {
    words: wordList(code, ['state', 'group', 'you', 'play']),
    teams: Object.fromEntries(Object.entries(teams).map(([key, { who, rows }]) => [key, { who, rows, tape: tapes[key] }])),
    looks: looksOf(asset, Object.values(teams).flatMap(({ who }) => who.map(({ id }) => CAST[id]))),
  }
  const html = `<div class="site examples"><header class="opening"><h1>${t('ex.h')}</h1><p class="lead">${t('ex.p')}</p><p class="small">${t('ex.pack')}</p></header>
${Object.entries(teams).map((entry) => example(entry, tapes[entry[0]], t, code)).join('\n')}
<section class="last"><p class="lead">${t('ex.next')}</p><p class="small">${t('shelf.note')}</p></section>${foot(t, code, '/examples')}${data(known)}</div>`
  return { route: '/examples', title: plain(t('ex.title')), description: plain(t('ex.p')), html, script: './client/examples.js' }
}
