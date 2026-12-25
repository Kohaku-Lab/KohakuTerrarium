import { plain } from '../../words/index.mjs'
import { scenesOf } from '../screens/scene.mjs'

/** What one sees of creatures at work: the pages of the docs about it, and the middle of what matters on a computer and on a tablet. */
const VIEWS = {
  talk: { pages: ['guides/getting-started'], at: 0.485, tablet: 0.45 },
  ask: { pages: ['guides/proposals'], at: 0.75, tablet: 0.45 },
  studio: { pages: ['guides/raising-creatures', 'tutorials/first-package-in-studio'], at: 0.43, tablet: 0.32, phone: 'see.alt.studio-phone' },
  screen: { pages: ['guides/browser', 'guides/computer-use'], at: 0.75, tablet: 0.45 },
  machines: { pages: ['guides/laboratory'], at: 0.3, tablet: 0.57, phone: 'see.alt.machines-phone' },
  outside: { pages: ['guides/use-from-outside'], at: 0.5, tablet: 0.5, beside: 'phone' },
  gems: { pages: ['guides/gems'], at: 0.36, tablet: 0.45 },
}

/** The recorded moments: every text can be read, and the chosen one shows its picture. */
export function views(t, code, asset) {
  const scene = scenesOf({ folder: 'views', asset, code, t })
  const items = Object.entries(VIEWS).map(([name, { pages, at, tablet, beside, phone }], i) => {
    const alt = `see.alt.${name}`
    const links = pages.map((page) => `<a href="/${code}/docs/${page}">${t(`see.to.${page.split('/')[1]}`)}</a>`).join(' ')
    return `<article data-view="${name}"><div class="said"><h3><label><input type="radio" name="view" value="${name}"${i ? '' : ' checked'}>${t(`see.${name}`)}</label></h3><p>${t(`see.${name}.p`)}</p><p class="to">${links}</p></div>
${scene(name, { computer: { alt, at }, ...(tablet && { tablet: { alt, at: tablet }, phone: { alt: phone ?? alt } }) }, { beside })}</article>`
  })
  return `<section class="see" id="see" aria-labelledby="see-h"><h2 id="see-h">${t('see.h')}</h2><p class="lead">${t('see.p')}</p>
<div class="views" role="radiogroup" aria-label="${plain(t('see.h'))}">${items.join('\n')}</div><p class="small">${t('see.note')}</p></section>`
}
