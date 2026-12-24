import { plain, wordList, wordsFor } from '../words/index.mjs'
import { CAST } from '../figures/cast.mjs'
import { looksOf } from '../figures/pictures.mjs'
import { data, foot } from './bits.mjs'
import { anatomy } from './build/anatomy.mjs'
import { bench } from './build/bench.mjs'
import { ground } from './build/ground.mjs'
import { sockets } from './build/sockets.mjs'

/** Shows one of each set before the page is drawn; without scripts all of them are in view. */
const LIVE = '<script>document.currentScript.parentElement.classList.add("live")</script>'

/** The page about KT as a foundation, in one language: what stands on it, a creature's body, code for each job, and the sockets. */
export function build({ code, asset }) {
  const t = wordsFor(code)
  const begin = `<section class="begin" aria-labelledby="begin-h"><h2 id="begin-h">${t('begin.h')}</h2><ul>${['python', 'creature', 'examples'].map((name) => `<li>${t(`begin.${name}`)}</li>`).join('')}</ul></section>`
  const html = `<div class="site build">${LIVE}${ground(t, asset)}${anatomy(t, asset)}${bench(t, code, asset)}${sockets(t, code, asset)}${begin}${foot(t, code, '/build')}${data({ words: wordList(code, ['state', 'turn']), looks: looksOf(asset, ['clerk', 'writer', 'editor', 'general', 'watcher', 'planner'].map((name) => CAST[name])) })}</div>`
  return { route: '/build', title: plain(t('build.title')), description: plain(t('build.lead')), image: asset(`./assets/cards/build-${code}.png`), html, script: './client/build.js' }
}
