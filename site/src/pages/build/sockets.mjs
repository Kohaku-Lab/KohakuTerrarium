import { figure } from '../../figures/pictures.mjs'
import { plain } from '../../words/index.mjs'

/** Where one's own code goes, and the line that says so in it. */
const SOCKETS = {
  trigger: 'wait_for_trigger()',
  input: 'get_input()',
  plugin: 'pre_tool_execute()',
  tool: '@kt.tool',
  subagent: 'system_prompt, tools',
  output: 'write()',
}

/** The places in a creature that take one's own code, and the package around them. */
export function sockets(t, code, asset) {
  const slots = Object.entries(SOCKETS).map(([name, line]) => `<a class="slot at-${name}" href="/${code}/docs/${plain(t(`slot.${name}.at`))}"><b>${t(`slot.${name}`)}</b><span>${t(`slot.${name}.p`)}</span><code>${line}</code></a>`)
  return `<section class="sockets" aria-labelledby="sockets-h"><header><h2 id="sockets-h">${t('slot.h')}</h2><p class="lead">${t('slot.p')}</p></header>
<div class="map"><svg class="flow" aria-hidden="true"></svg><div class="crate"><span class="lid">${t('slot.lid')}</span>${slots.join('')}<div class="core">${figure(asset, 'clerk', { size: 150, state: 'working' })}<b class="stand">${t('slot.core')}</b></div></div></div>
<a class="pack" href="/${code}/docs/guides/packages"><b>${t('slot.pack')}</b><span>${t('slot.pack.p')}</span><code>kt install @name</code></a></section>`
}
