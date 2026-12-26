import release from '../data/release.json' with { type: 'json' }
import { plain } from '../words/index.mjs'
import { INSTALL, command } from './bits.mjs'
import { managers } from './managers.mjs'

const SYSTEMS = ['windows', 'macos', 'linux', 'phone']
/** The files offered at once; the download page has the others. */
const OFFERED = { windows: ['exe', 'msi'], macos: ['dmg'], linux: ['appimage-x64', 'deb-x64', 'rpm-x64'] }

const ARROW = '<svg viewBox="0 0 16 16" aria-hidden="true"><path d="M8 2.5v8M4.5 7.5 8 11l3.5-3.5M3 13.5h10"/></svg>'

export const megabytes = (bytes) => `${Math.round(bytes / 1e6)}\u00a0MB`
export const extension = (name) => `.${name.split('.').pop()}`

const offer = (kind, t) => {
  const entry = release.files.find((file) => file.kind === kind)
  const name = extension(entry.name)
  return `<li><a class="button main get" href="${entry.url}" aria-label="${plain(t('in.get'))} ${name}">${ARROW}<b><span>${t('in.get')} </span>${name}</b></a><small>${t(`file.${kind}`)} · ${megabytes(entry.size)}</small></li>`
}

/**
 * The two products beside each other, for one system at a time. Without a known
 * system both commands show, and the app leads to the list of all files.
 */
export function install(t, code, packaged) {
  const line = (systems, key, text) => `<div data-on="${systems} any"><p>${t(key)}</p>${command(text, t).replace('data-copy', `data-copy data-word="${plain(t('copy'))}"`)}</div>`
  const choice = SYSTEMS.map((name) => `<label><input type="radio" name="system" value="${name}"><span>${t(name === 'phone' ? 'in.phone' : name)}</span></label>`)
  const files = Object.entries(OFFERED).map(([system, kinds]) => `<div data-on="${system}"><ul>${kinds.map((kind) => offer(kind, t)).join('')}</ul>${managers('app', system, t, packaged)}</div>`)
  const typed = Object.keys(OFFERED).map((system) => [system, managers('terminal', system, t, packaged)]).filter(([, folded]) => folded).map(([system, folded]) => `<div data-on="${system}">${folded}</div>`)
  const every = `<div data-on="any"><p>${t('in.any')}</p><ul>${Object.keys(OFFERED).map((name) => `<li><a class="button" href="/${code}/download#app">${t(name)}</a></li>`).join('')}</ul></div>`
  return `<section class="install" id="start" aria-label="${plain(t('in.h'))}">
<fieldset><legend>${t('in.for')}</legend>${choice.join('')}</fieldset>
<div class="two" data-on="windows macos linux any"><section id="start-terminal"><h2>${t('term.h')} <small>${t('in.term')}</small></h2>${line('windows', 'term.windows', INSTALL.windows)}${line('macos linux', 'term.unix', INSTALL.unix)}${typed.join('')}</section>
<section id="start-app"><h2>${t('app.h')} <small>${t('in.app')}</small></h2>${files.join('')}${every}</section></div>
<section class="mobile" id="start-phone" data-on="phone"><h2>${t('phone.h')}</h2><p>${t('in.phone.p')}</p><ul><li><a class="button main" href="/${code}/download#phone">${t('in.phone.how')}</a></li><li data-android><a class="button" href="${release.android.url}">${t('in.phone.app', { version: release.android.version })}</a></li></ul></section>
<p class="small" data-on="windows macos linux any">${t('in.more')}</p>
</section>
<script>{
const agent = navigator.userAgent, touch = navigator.maxTouchPoints > 1
const apple = /iPhone|iPad/.test(agent) || (/Mac/.test(agent) && touch)
const system = apple || /Android/.test(agent) ? "phone" : /Windows/.test(agent) ? "windows" : /Mac/.test(agent) ? "macos" : /Linux/.test(agent) ? "linux" : ""
if (system) document.querySelector('.install input[value="' + system + '"]').checked = true
if (apple) document.querySelector('.install [data-android]').hidden = true
}</script>`
}
