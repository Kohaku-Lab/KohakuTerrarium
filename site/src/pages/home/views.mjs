import { plain } from '../../words/index.mjs'
import { shotOf } from '../shot.mjs'

/** What one sees of creatures at work, and the pages of the docs about it. */
const VIEWS = {
  talk: ['guides/getting-started'],
  ask: ['guides/proposals'],
  studio: ['guides/raising-creatures', 'tutorials/first-package-in-studio'],
  screen: ['guides/browser', 'guides/computer-use'],
  machines: ['guides/laboratory'],
  outside: ['guides/use-from-outside'],
  gems: ['guides/gems'],
}
const WIDE = [1360, 850]
const PHONE = [390, 844]

/** The recorded moments: every text can be read, and the chosen one shows its picture. */
export function views(t, code, asset) {
  const shot = shotOf({ folder: 'views', asset, code, t })
  const items = Object.entries(VIEWS).map(([name, pages], i) => {
    const slim = name === 'machines' ? [1400, 437] : PHONE
    const links = pages.map((page) => `<a href="/${code}/docs/${page}">${t(`see.to.${page.split('/')[1]}`)}</a>`).join(' ')
    return `<article data-view="${name}"><div class="said"><h3><label><input type="radio" name="view" value="${name}"${i ? '' : ' checked'}>${t(`see.${name}`)}</label></h3><p>${t(`see.${name}.p`)}</p><p class="to">${links}</p></div>
<figure>${shot(name, WIDE, 'broad', `see.alt.${name}`)}${shot(`${name}-phone`, slim, 'slim', name === 'studio' ? 'see.alt.studio-phone' : `see.alt.${name}`)}</figure></article>`
  })
  return `<section class="see" id="see" aria-labelledby="see-h"><h2 id="see-h">${t('see.h')}</h2><p class="lead">${t('see.p')}</p>
<div class="views" role="radiogroup" aria-label="${plain(t('see.h'))}">${items.join('\n')}</div><p class="small">${t('see.note')}</p></section>`
}
