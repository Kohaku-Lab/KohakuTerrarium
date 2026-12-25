import { spotsOf } from '../screens/spot.mjs'

/** What one sees of creatures at work: the pages of the docs about it, and the cut-outs of those that a picture says better. */
const VIEWS = {
  talk: { pages: ['guides/getting-started'] },
  ask: { pages: ['guides/proposals'], cuts: ['ask-line', 'ask-answer'] },
  studio: { pages: ['guides/raising-creatures', 'tutorials/first-package-in-studio'], cuts: ['studio'] },
  screen: { pages: ['guides/browser', 'guides/computer-use'] },
  machines: { pages: ['guides/laboratory'] },
  outside: { pages: ['guides/use-from-outside'], cuts: ['outside', 'outside-phone'] },
  gems: { pages: ['guides/gems'] },
}

/** Seven things in words, three of them with the place in KT where they happen. */
export function views(t, code, asset) {
  const { spot } = spotsOf({ asset, code, t })
  const items = Object.entries(VIEWS).map(([name, { pages, cuts }]) => {
    const links = pages.map((page) => `<a href="/${code}/docs/${page}">${t(`see.to.${page.split('/')[1]}`)}</a>`).join(' ')
    return `<article><h3>${t(`see.${name}`)}</h3><p>${t(`see.${name}.p`)}</p><p class="to">${links}</p>${cuts ? spot(cuts.map((cut) => [cut, `see.alt.${cut}`])) : ''}</article>`
  })
  return `<section class="see" id="see" aria-labelledby="see-h"><h2 id="see-h">${t('see.h')}</h2>
<div class="views">${items.join('\n')}</div><p class="small">${t('see.note')}</p></section>`
}
