import release from '../data/release.json'
import { plain, wordsFor } from '../words/index.mjs'

const LOCAL = 'https://terrarium.kohaku-lab.org'
const LINES = {
  unix: `curl -fsSL ${LOCAL}/install.sh | sh`,
  windows: `irm ${LOCAL}/install.ps1 | iex`,
}
const COPY = '<svg class="icon" viewBox="0 0 32 32" aria-hidden="true"><use href="#icon-copy"/></svg>'

const size = (bytes) => `${Math.round(bytes / 1e6)} MB`
const kind = (name) => `.${name.split('.').pop()}`

/** Puts the visitor's own system first, before the page is drawn. */
const ORDER = `<script>{
const agent = navigator.userAgent, touch = navigator.maxTouchPoints > 1
const own = /Android|iPhone|iPad/.test(agent) || (/Mac/.test(agent) && touch) ? "phone" : /Win/.test(agent) ? "windows" : /Mac/.test(agent) ? "macos" : "linux"
document.querySelectorAll('[data-for~="' + own + '"]').forEach((part) => { part.dataset.own = ""; part.parentElement.prepend(part) })
}</script>`

const command = (line, label) => `<figure class="line"><pre tabindex="0"><code>${line}</code></pre><button type="button" class="tool" data-copy aria-label="${label}">${COPY}</button></figure>`

function file(entry, t, main) {
  return `<li><a class="file${main ? ' main' : ''}" href="${entry.url}"><b>${t(`file.${entry.kind}`)}</b><span>${kind(entry.name)} · ${size(entry.size)}</span></a></li>`
}

function system(name, t) {
  const files = release.files.filter((entry) => entry.system === name)
  return `<section data-for="${name}"><h3>${t(name)}</h3><ul class="files">${files.map((entry, index) => file(entry, t, index === 0)).join('')}</ul><p class="small">${t(`app.${name}`)}</p></section>`
}

/** The download page in one language: two products side by side, then the phone, then the first steps. */
export function download({ code }) {
  const t = wordsFor(code)
  const copy = plain(t('copy'))
  const date = new Date(release.published).toLocaleDateString(code, { year: 'numeric', month: 'long', day: 'numeric', timeZone: 'UTC' })
  const uses = [['kt-ui', 'term.ui'], ['kt serve start', 'term.serve'], ['kt self-update', 'term.update'], ['kt self-uninstall', 'term.remove']]
  const docker = `docker run -d -p 8001:8001 -v kt:/home/kt/.kohakuterrarium ${release.image}`
  const files = [...release.files, release.android]

  const html = `<div class="download">
<header class="lead"><h1>${t('dl.title')}</h1><p>${t('dl.lead')}</p><p class="small">${t('dl.version', { version: release.version, date, notes: release.notes })}</p></header>
<div class="order">
<div class="ways">
<section class="way" id="terminal" aria-labelledby="terminal-h"><h2 id="terminal-h">${t('term.h')}</h2><p class="what">${t('term.p')}</p>
<div class="order"><section data-for="macos linux"><h3>${t('term.unix')}</h3>${command(LINES.unix, copy)}</section>
<section data-for="windows"><h3>${t('term.windows')}</h3>${command(LINES.windows, copy)}</section></div>
<p class="small">${t('term.scope', { unix: '/install.sh', windows: '/install.ps1' })}</p>
<h3>${t('term.after')}</h3><dl class="uses">${uses.map(([line, key]) => `<div><dt><code>${line}</code></dt><dd>${t(key)}</dd></div>`).join('')}</dl>
<p class="small">${t('term.needs')}</p>
<details><summary>${t('term.pip')}</summary>${command('pip install "kohakuterrarium[ktui]"', copy)}<p class="small">${t('term.pip.p')}</p></details>
<details><summary>${t('term.docker')}</summary>${command(docker, copy)}<p class="small">${t('term.docker.p')}</p></details>
</section>
<section class="way" id="app" aria-labelledby="app-h"><h2 id="app-h">${t('app.h')}</h2><p class="what">${t('app.p')}</p>
<div class="order">${['windows', 'macos', 'linux'].map((name) => system(name, t)).join('\n')}</div>
</section>
</div>
<section class="phone" id="phone" data-for="phone"><h2>${t('phone.h')}</h2><div><p>${t('phone.p')}</p><ul class="files">${file(release.android, t)}</ul><p class="small">${t('phone.old', { version: release.android.version })}</p></div></section>
</div>
${ORDER}
<section class="then" id="then"><h2>${t('then.h')}</h2><p>${t('then.app')}</p>
<ol><li><p>${t('then.model')}</p>${command('kt login codex', copy)}</li><li><p>${t('then.biome')}</p>${command('kt install @kt-biome', copy)}</li><li><p>${t('then.run')}</p>${command('kt-ui @kt-biome/creatures/general', copy)}</li></ol></section>
<details class="sums" id="checksums"><summary>${t('sum.h')}</summary><p class="small">${t('sum.p')}</p><dl>${files.map((entry) => `<div><dt>${entry.name}</dt><dd><code>${entry.sha256}</code></dd></div>`).join('')}</dl></details>
</div>`
  return { route: '/download', title: plain(t('dl.title')).replace(/ ?KohakuTerrarium/, ''), description: plain(t('dl.lead')), html, script: './client/download.js' }
}
