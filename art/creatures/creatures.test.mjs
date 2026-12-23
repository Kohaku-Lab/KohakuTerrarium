import assert from 'node:assert/strict'
import { test } from 'node:test'
import { drawCreature } from './index.mjs'

const STATES = ['idle', 'working', 'waiting']
const parts = (svg, name) => svg.split(`"kc-${name}`).length - 1
const shape = (svg) => svg.replace(/kc-is-\w+/, '')

test('every creature is drawn with real numbers in every state, size and coat', () => {
  for (const state of STATES) for (const size of [16, 32, 200]) for (const tools of [0, 1, 40]) for (const coat of ['state', 'pale', 'plain']) {
    const svg = drawCreature({ tools, triggers: 5, subagents: 5, privileged: true, coat, own: { tools: 1, prompt: true } }, { state, size })
    assert.doesNotMatch(svg, /NaN|undefined|Infinity/, `${state} ${size} ${tools} ${coat}`)
    assert.equal(svg.split('<g').length, svg.split('</g>').length)
  }
})

test('the states differ in shape, not only in colour', () => {
  for (const size of [16, 32, 64]) assert.equal(new Set(STATES.map((state) => shape(drawCreature({ tools: 6 }, { state, size })))).size, 3)
})

test('the parts of a config become organs, from a list or a number', () => {
  const draw = (creature) => drawCreature(creature, { state: 'working', size: 64 })
  assert.equal(draw({ tools: ['bash', 'read'], triggers: ['timer'], subagents: ['explore'] }), draw({ tools: 2, triggers: 1, subagents: 1 }))
  const fins = (tools) => parts(draw({ tools }), 'fin')
  assert.equal(fins(3) - fins(0), 3)
  assert.equal(fins(40) - fins(0), 9)
  assert.equal(parts(draw({ triggers: 2 }), 'feeler'), 4)
  assert.equal(parts(draw({ subagents: 2 }), 'fish'), 2)
  assert.equal(parts(draw({ privileged: true }), 'spot'), 1)
})

test('only what a creature did not inherit is marked, each part on its own organ', () => {
  const full = { tools: 6, triggers: 2, subagents: 2 }
  const marked = (own) => [...new Set([...drawCreature({ ...full, own }, { state: 'working', size: 64 }).matchAll(/kc-(\w+) kc-own/g)].map((match) => match[1]))]
  assert.deepEqual(marked(undefined), [])
  assert.deepEqual(marked({ prompt: true }), ['skin'])
  assert.deepEqual(marked({ model: true }), ['horn'])
  assert.deepEqual(marked({ tools: 1 }), ['fin'])
  assert.deepEqual(marked({ triggers: 1 }), ['feeler'])
  assert.deepEqual(marked({ subagents: 1 }).sort(), ['fin', 'skin'])
  assert.equal(drawCreature({ ...full, own: { tools: 6 } }, { state: 'working', size: 64 }).split('kc-fin kc-own').length - 1, 6)
})

test('an icon is the head alone, unless the whole body is asked for', () => {
  assert.equal(parts(drawCreature({}, { size: 16 }), 'leg'), 0)
  assert.equal(parts(drawCreature({}, { size: 16, state: 'waiting' }), 'gill'), 4)
  assert.ok(parts(drawCreature({}, { size: 16, part: 'whole' }), 'leg') > 0)
  assert.equal(parts(drawCreature({}, { size: 200, part: 'head' }), 'leg'), 0)
})

test('a label is escaped', () => {
  assert.match(drawCreature({}, { label: 'a "b" <c>' }), /aria-label="a &quot;b&quot; &lt;c>"/)
})
