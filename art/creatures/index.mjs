import { axolotl } from './axolotl.mjs'

const count = (value) => (Array.isArray(value) ? value.length : Number(value) || 0)
const counts = ({ prompt = false, model = false, tools = 0, triggers = 0, subagents = 0 } = {}) => ({ prompt, model, tools: count(tools), triggers: count(triggers), subagents: count(subagents) })

/**
 * Draw a creature as an SVG string.
 *
 * `creature` holds the parts of its config: `tools`, `triggers` and `subagents`
 * as lists or numbers, and `privileged`. `own` holds the same parts, and `prompt`
 * and `model` as true or false, for what it did not inherit; they are drawn in
 * iolite. `coat` is `state` (coloured by the state), `pale` (the mark: a pale
 * body with dark blue horns) or `plain` (grey, for showing `own`).
 *
 * `state` is `idle`, `working` or `waiting`. `size` in pixels picks the level of
 * detail. Up to 22 px only the head is drawn; `part` is `head` or `whole` to
 * choose. `flip` makes it look to the left, `still` stops all movement.
 */
export function drawCreature(creature = {}, { size = 64, state = 'idle', part = size <= 22 ? 'head' : 'whole', flip = false, still = false, label = '' } = {}) {
  const { coat = 'state', privileged = false, own } = creature
  const detail = size <= 22 ? 0 : size <= 44 ? 1 : 2
  const inside = axolotl({ ...counts(creature), privileged, own: counts(own) }, { state, detail, part })
  const name = label ? ` role="img" aria-label="${escape(label)}"` : ' aria-hidden="true"'
  const classes = `kc kc-coat-${coat} kc-is-${state}${still ? ' kc-still' : ''}`
  return `<svg class="${classes}" width="${size}" height="${size}" viewBox="0 0 100 100"${name}>${flip ? `<g transform="translate(100 0) scale(-1 1)">${inside}</g>` : inside}</svg>`
}

const escape = (text) => String(text).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;')
