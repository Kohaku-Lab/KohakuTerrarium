/** Which device a recorded moment is shown on. */
import assert from 'node:assert/strict'
import test from 'node:test'
import { kindFor } from '../src/client/screens/kinds.mjs'

const BOTH = ['computer', 'phone']
const CASES = [
  ['nothing chosen: the own device', BOTH, { own: 'phone' }, 'phone'],
  ['a choice goes before the own device', BOTH, { chosen: ['computer'], own: 'phone' }, 'computer'],
  ['a scene without the chosen device keeps the own one', BOTH, { chosen: ['terminal'], own: 'phone' }, 'phone'],
  ['the terminal chosen in one scene leaves the others as they were', BOTH, { chosen: ['terminal', 'phone'], own: 'computer' }, 'phone'],
  ['a tablet without a tablet picture gets that of a computer', BOTH, { own: 'tablet' }, 'computer'],
  ['a phone without a phone picture gets that of a tablet', ['computer', 'tablet'], { own: 'phone' }, 'tablet'],
  ['a scene about a phone shows it first', [...BOTH, 'terminal'], { first: 'phone', own: 'computer' }, 'phone'],
  ['but not against a choice', [...BOTH, 'terminal'], { chosen: ['computer'], first: 'phone', own: 'phone' }, 'computer'],
]
for (const [name, kinds, wishes, shown] of CASES) test(name, () => assert.equal(kindFor(kinds, wishes), shown))
