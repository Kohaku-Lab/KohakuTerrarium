import assert from 'node:assert/strict'
import { test } from 'node:test'
import { drawCreature } from './index.mjs'

const PLANS = ['isopod', 'jellyfish', 'axolotl']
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

test('a child has one marked organ, and its parent has none', () => {
  for (const plan of PLANS) {
    assert.equal(parts(drawCreature({ plan }, { state: 'working' }), 'kc-own'), 0)
    for (const [own, body] of [['tool', { tools: 7 }], ['sense', { senses: 3 }], ['young', { young: 1 }]]) {
      assert.ok(parts(drawCreature({ plan, ...body, own }, { state: 'working', size: 64 }), 'kc-own') > 0, `${plan} ${own}`)
    }
  }
})
