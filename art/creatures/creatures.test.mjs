import assert from 'node:assert/strict'
import { test } from 'node:test'
import { drawCreature } from './index.mjs'
import { OUTLINES } from './plans/fish.mjs'

const PLANS = ['dragon', 'fish', 'jellyfish', 'axolotl', 'isopod']
const STATES = ['idle', 'working', 'waiting']
const parts = (svg, name) => svg.split(name).length - 1

test('every body can be drawn in every state and size, with real numbers', () => {
  for (const plan of PLANS) for (const state of STATES) for (const size of [16, 32, 200]) for (const tools of [0, 1, 9]) {
    const svg = drawCreature({ plan, tools, young: 2, privileged: true }, { state, size })
    assert.doesNotMatch(svg, /NaN|undefined|Infinity/, `${plan} ${state} ${size} ${tools}`)
    assert.equal(parts(svg, '<g'), parts(svg, '</g>'))
  }
})

test('the three states have different shapes, not only different colours', () => {
  for (const plan of PLANS) for (const size of [16, 64]) {
    const shapes = STATES.map((state) => drawCreature({ plan }, { state, size }).replace(/kc-is-\w+/, ''))
    assert.equal(new Set(shapes).size, 3, plan)
  }
})

test('every outline of the fish family is its own', () => {
  const shapes = Object.keys(OUTLINES).map((outline) => drawCreature({ plan: 'fish', outline }, { size: 16 }))
  assert.equal(new Set(shapes).size, 5)
  for (const shape of shapes) assert.doesNotMatch(shape, /NaN|undefined/)
})

test('the dragon is its head at the size of an icon, and can be drawn whole', () => {
  const draw = (size, part) => drawCreature({ plan: 'dragon', senses: 0 }, { size, part, still: true })
  assert.equal(parts(draw(16), 'kc-horn'), 4)
  assert.equal(parts(drawCreature({ plan: 'dragon' }, { size: 16, state: 'waiting' }), 'kc-gill'), 4)
  assert.equal(parts(draw(16), 'kc-coil'), 1)
  assert.equal(parts(draw(16), 'kc-leg'), 0)
  assert.ok(parts(draw(16, 'whole'), 'kc-leg') > 0)
  assert.equal(parts(draw(200, 'head'), 'kc-leg'), 0)
})

test('a child has one marked organ, and its parent has none', () => {
  for (const plan of PLANS) {
    assert.equal(parts(drawCreature({ plan }, { state: 'working' }), 'kc-own'), 0)
    for (const [own, body] of [['tool', { tools: 7 }], ['sense', { senses: 3 }], ['young', { young: 1 }]]) {
      assert.ok(parts(drawCreature({ plan, ...body, own }, { state: 'working', size: 64 }), 'kc-own') > 0, `${plan} ${own}`)
    }
  }
})
