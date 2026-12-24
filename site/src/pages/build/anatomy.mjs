import { gems } from '../../figures/gems.mjs'
import { animal, figure } from '../../figures/pictures.mjs'
import { plain } from '../../words/index.mjs'
import { length, marked, source } from './source.mjs'

const TOOL = `@kt.tool
def check_stock(item: str) -> str:
    """How many of a plant we have."""
    return f"{item}: {STOCK.get(item, 0)}"`
const SESSION = `clerk = await engine.add_creature(
    "creatures/clerk", session="clerk.kohakutr"
)`
/** The parts, by the side of the picture they are named on. Those without code of their own show the config. */
const PARTS = { left: ['subagents', 'triggers', 'plugins', 'tools', 'session'], right: ['controller', 'memory', 'input', 'output', 'prompt'] }
const CODE = { tools: TOOL, session: SESSION }
const FIRST = 'tools'

const parts = { tools: 18, triggers: 2, subagents: 2 }
/** Four creatures of one line: who it is, and what it wears. */
const KIN = {
  base: ['general', { parts }],
  prompt: ['researcher', { parts, own: { prompt: true } }],
  tool: ['watcher', { parts: { ...parts, tools: 19 }, own: { tools: 1 } }],
  sub: ['planner', { parts: { ...parts, subagents: 3 }, own: { subagents: 1 } }],
}

/** The body of a creature: each part of it is a few lines of its setup. */
export function anatomy(t, asset) {
  const config = marked('creatures/whole/config.yaml')
  const label = plain(t('bench.code'))
  const picture = `<div class="body" role="img" aria-label="${plain(t('body.alt'))}"><img src="${asset('./assets/looks/sapphire-large.webp')}" alt="" width="480" height="480">${animal(asset, 'axolotl', 72)}${animal(asset, 'axolotl', 56)}</div>`
  const names = Object.entries(PARTS).flatMap(([side, parts]) => parts.map((name) => `<button type="button" data-part="${name}" class="${side}" aria-pressed="${name === FIRST}"><b>${t(`part.${name}`)}</b><span>${t(`part.${name}.on`)}</span></button>`))
  const sheets = Object.values(PARTS).flat().map((name) => {
    const code = CODE[name] ?? config[name]
    return `<div class="part${name === FIRST ? ' on' : ''}" data-part="${name}"><h3>${t(`part.${name}`)} <span>${t(`part.${name}.on`)} · ${length(code, t)}</span></h3><p>${t(`part.${name}.p`)}</p>${source(code, CODE[name] ? 'python' : 'yaml', label)}</div>`
  })
  const kin = Object.entries(KIN).map(([name, [who, creature]]) => `<figure>${figure(asset, who, { size: 104 })}${gems(creature, 104)}<figcaption>${t(`kin.${name}`)}</figcaption></figure>`)
  return `<section class="anatomy" id="anatomy" aria-labelledby="anatomy-h"><header><h2 id="anatomy-h">${t('body.h')}</h2><p class="lead">${t('body.p')}</p></header>
<div class="atlas"><div class="plate" data-lit="${FIRST}"><svg class="leads" aria-hidden="true"></svg>${picture}<div class="names">${names.join('')}</div></div>
<div class="about"><div class="parts">${sheets.join('')}</div><p class="turn" hidden aria-live="polite"></p><button type="button" class="button play">${t('turn.play')}</button></div></div>
<div class="kin">${kin.join('')}<p>${t('kin.p')}</p></div></section>`
}
