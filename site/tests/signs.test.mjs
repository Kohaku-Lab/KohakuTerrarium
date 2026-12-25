/** The state of a creature has the same sign here and in the page of KT. */
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'

import { ASKS_SIGN, IDLE_RING } from '../../src/kohakuterrarium-frontend/src/design/signs.js'

const read = (name) => readFileSync(new URL(name, import.meta.url), 'utf8')
const css = read('../src/figures/figure.css')
const rule = (state) => css.match(new RegExp(`\\.dot-state${state ? `:is\\(\\[data-state="${state}"\\][^{]*` : ' '}\\{([^}]*)\\}`))[1]

test('idle, working and waiting are drawn as KT draws them', () => {
  assert.match(IDLE_RING, /border-2 border-solid border-aquamarine$/)
  assert.match(rule(''), /border: 2px solid var\(--kg-mark-aquamarine\)/)
  assert.doesNotMatch(rule(''), /background/)
  const status = read('../../src/kohakuterrarium-frontend/src/features/session/model/creatureStatus.js')
  assert.match(status, /busy: \{[^}]*dot: "bg-aquamarine"/)
  assert.match(rule('working'), /background: var\(--kg-mark-aquamarine\)/)
  assert.equal(ASKS_SIGN, 'i-carbon-help text-amber')
  assert.match(rule('waiting'), /background: var\(--kg-mark-amber\)/)
})
