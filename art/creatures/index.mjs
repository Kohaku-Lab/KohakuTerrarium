import { axolotl } from './plans/axolotl.mjs'
import { dragon } from './plans/dragon.mjs'
import { fish } from './plans/fish.mjs'
import { isopod } from './plans/isopod.mjs'
import { jellyfish } from './plans/jellyfish.mjs'

const PLANS = { dragon, fish, jellyfish, axolotl, isopod }

/** What a creature has when its config does not say. */
const BODY = { tools: 6, senses: 2, young: 0, privileged: false, own: '' }

/**
 * Draw a creature as an SVG string.
 *
 * `body` comes from its config: `plan` (the body of its family), `tools` and
 * `senses` (how many groups of tools, how many triggers and inputs), `young`
 * (sub-agents), `privileged`, `coat` (`pale`: a pale body with dark blue horns, the
 * state only on belly, muzzle and small gills), and `own`: the organ that differs from its
 * parent, `tool`, `sense` or `young`. `state` is `idle`, `working` or
 * `waiting`. A smaller `size` draws fewer and thicker parts. `part` picks
 * `head` or `whole` for a body that can be shown by its head.
 */
export function drawCreature(body, { size = 64, state = 'idle', still = false, label = '', part = '' } = {}) {
  const detail = size <= 22 ? 0 : size <= 44 ? 1 : 2
  const inside = PLANS[body.plan]({ ...BODY, ...body }, { state, detail, part })
  const name = label ? ` role="img" aria-label="${label}"` : ' aria-hidden="true"'
  return `<svg class="kc kc-${body.plan}${body.coat ? ` kc-coat-${body.coat}` : ''} kc-is-${state}${still ? ' kc-still' : ''}" width="${size}" height="${size}" viewBox="0 0 100 100"${name}>${inside}</svg>`
}
