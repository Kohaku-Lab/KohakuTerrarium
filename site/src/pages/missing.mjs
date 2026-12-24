import { figure } from '../figures/pictures.mjs'
import { plain, wordsFor } from '../words/index.mjs'
import { foot } from './bits.mjs'

/** The page a wrong address below a language gets. */
export function missing({ code, asset }) {
  const t = wordsFor(code)
  const html = `<div class="missing"><div class="w-name">${figure(asset, 'planner', { size: 190 })}<span class="stand">404</span></div>
<h1>${t('missing.h')}</h1><p class="lead">${t('missing.p')}</p>
<p class="ways-on"><a class="button main" href="/${code}">${t('missing.home')}</a><button type="button" class="button" data-search-open aria-haspopup="dialog">${t('missing.search')}</button></p></div>
<div class="site">${foot(t, code)}</div>`
  return { route: '/404', title: plain(t('missing.h')), description: plain(t('missing.p')), html, script: './client/missing.js', noindex: true }
}
