import { spotsOf } from '../screens/spot.mjs'

/** What carries creatures while nobody looks, with the pages of the docs about it. */
const ALIVE = {
  wakes: { pages: ['guides/gems', 'guides/goal'] },
  lasts: { pages: ['guides/models-and-keys', 'guides/laboratory'] },
  keeps: { pages: ['concepts/modules/history-and-compaction', 'guides/cost'] },
  place: { pages: ['guides/browser', 'guides/computer-use'] },
}
/** What makes them easy to keep, and the cut-outs of what a picture says better. */
const KEPT = {
  start: { pages: ['guides/getting-started', 'guides/terminal-commands'] },
  learn: { pages: ['tutorials/start-here'] },
  ask: { pages: ['guides/proposals'], cuts: ['ask-line', 'ask-answer'] },
  studio: { pages: ['guides/raising-creatures', 'tutorials/first-package-in-studio'], cuts: ['studio'] },
  outside: { pages: ['guides/ktui', 'guides/desktop-app', 'guides/vscode', 'guides/use-from-outside'], cuts: ['outside', 'outside-phone'] },
}

/** Short texts, each with its links and, where it has one, the place in KT it speaks of. */
function texts(entries, t, code, spot) {
  return Object.entries(entries).map(([name, { pages, cuts }]) => {
    const links = pages.map((page) => `<a href="/${code}/docs/${page}">${t(`see.to.${page.split('/').at(-1)}`)}</a>`).join(' ')
    return `<article><h3>${t(`see.${name}`)}</h3><p>${t(`see.${name}.p`)}</p><p class="to">${links}</p>${cuts ? spot(cuts.map((cut) => [cut, `see.alt.${cut}`])) : ''}</article>`
  }).join('\n')
}

/** What lets creatures live on their own, in words. */
export const alive = (t, code) => `<div class="views row">${texts(ALIVE, t, code)}</div>`

/** How anyone can keep one: installing, learning, making, looking after, deciding. */
export function kept(t, code, asset) {
  const { spot } = spotsOf({ asset, code, t })
  return `<section class="see" id="see" aria-labelledby="see-h"><h2 id="see-h">${t('see.h')}</h2><p class="lead">${t('see.p')}</p>
<div class="views">${texts(KEPT, t, code, spot)}</div><p class="small">${t('see.note')}</p></section>`
}
