import release from '../data/release.json' with { type: 'json' }
import { candidate, later, mark, soon, trial } from '../coming.mjs'
import { plain, wordsFor } from '../words/index.mjs'
import { INSTALL, ORDER, command, foot } from './bits.mjs'
import { extension, megabytes } from './install.mjs'
import { managers } from './managers.mjs'

function file(entry, t, main) {
  return `<li><a class="file${main ? ' main' : ''}" href="${entry.url}"><b>${extension(entry.name)}</b><span>${t(`file.${entry.kind}`)} · ${megabytes(entry.size)}</span></a></li>`
}

function system(name, t) {
  const files = release.files.filter((entry) => entry.system === name)
  const missing = later(t, 'app', name)
  if (missing) return `<section data-for="${name}"><h3>${t(name)}</h3>${missing}${managers('app', name, t)}</section>`
  return `<section data-for="${name}"><h3>${t(name)}</h3><ul class="files">${files.map((entry, index) => file(entry, t, index === 0 || name === 'windows')).join('')}</ul><p class="small">${t(name === 'macos' && !soon ? 'app.macos.signed' : `app.${name}`)}</p>${managers('app', name, t)}</section>`
}

/** The download page in one language: two products side by side, then the phone, then the first steps. */
export function download({ code }) {
  const t = wordsFor(code)
  const date = new Date(release.published).toLocaleDateString(code, { year: 'numeric', month: 'long', day: 'numeric', timeZone: 'UTC' })
  const uses = [['kt', 'term.ui', mark(t)], ['kt serve start', 'term.serve'], ['kt self-update', 'term.update'], ['kt self-uninstall', 'term.remove']]
  const docker = `docker run -d -p 8001:8001 -v kt:/home/kt/.kohakuterrarium ${release.image}`
  const files = [...release.files, release.android]

  const html = `<div class="download">
<header class="lead"><h1>${t('dl.title')}</h1><p>${t('dl.lead')}</p><p class="small">${t('dl.version', { version: release.version, date, notes: release.notes })}</p>${trial(t)}</header>
<div class="order">
<div class="ways">
<section class="way" id="terminal" aria-labelledby="terminal-h"><h2 id="terminal-h">${t('term.h')}</h2><p class="what">${t('term.p', { soon: mark(t) })}</p>
<div class="order"><section data-for="macos linux"><h3>${t('term.unix')}</h3>${command(INSTALL.unix, t)}${later(t, 'terminal', 'macos')}${managers('terminal', 'macos', t)}${managers('terminal', 'linux', t)}</section>
<section data-for="windows"><h3>${t('term.windows')}</h3>${command(INSTALL.windows, t)}${managers('terminal', 'windows', t)}</section></div>
<p class="small">${t('term.scope', { unix: '/install.sh', windows: '/install.ps1' })}</p>
<h3>${t('term.after')}</h3><dl class="uses">${uses.map(([line, key, more = '']) => `<div><dt><code>${line}</code>${more}</dt><dd>${t(key)}</dd></div>`).join('')}</dl>
<p class="small">${t('term.needs')}</p>
<details><summary>${t('term.pip')}</summary>${command(`pip install "kohakuterrarium[ktui]${candidate ? `==${release.version}` : ''}"`, t)}<p class="small">${t('term.pip.p')}</p></details>
<details><summary>${t('term.docker')}</summary>${command(docker, t)}<p class="small">${t('term.docker.p')}</p></details>
</section>
<section class="way" id="app" aria-labelledby="app-h"><h2 id="app-h">${t('app.h')}</h2><p class="what">${t('app.p')}</p>
<div class="order">${['windows', 'macos', 'linux'].map((name) => system(name, t)).join('\n')}</div>
</section>
</div>
<section class="phone" id="phone" data-for="phone"><h2>${t('phone.h')}</h2><div><p>${t('phone.p')}</p><ul class="files">${file(release.android, t)}</ul><p class="small">${t('phone.old', { version: release.android.version })}</p></div></section>
</div>
${ORDER}
<section class="then" id="then"><h2>${t('then.h')}</h2><p>${t('then.app', { soon: mark(t) })}</p>
<ol><li><p>${t('then.model')}</p>${command('kt login codex', t)}</li><li><p>${t('then.biome')}</p>${command('kt install @kt-biome', t)}</li><li><p>${t('then.run')}</p>${command('kt ui @kt-biome/creatures/general', t)}</li></ol></section>
<details class="sums" id="checksums"><summary>${t('sum.h')}</summary><p class="small">${t('sum.p')}</p><dl>${files.map((entry) => `<div><dt>${entry.name}</dt><dd><code>${entry.sha256}</code></dd></div>`).join('')}</dl></details>
</div>
<div class="site">${foot(t, code, '/download')}</div>`
  return { route: '/download', title: plain(t('dl.title')).replace(/ ?KohakuTerrarium/, ''), description: plain(t('dl.lead')), html, script: './client/download.js' }
}
