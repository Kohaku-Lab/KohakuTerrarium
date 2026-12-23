/** The story of the front page in five scenes: one session, and for one question a second one beside it. */
import { GROW, LOOK, along, change, says, scene, sends, wires } from '../../graph/beats.js'

export const LEVEL = { wide: 0.455, tall: 0.375 }
const LEAD = { tools: 3, privileged: true }
const WORKER = { tools: 18, triggers: 2 }

/** Where everybody is: alone in the middle, and beside a second jar. A wide stage has all creatures in one row and the channels below it. */
const WIDE = {
  alone: { tester: [0.09, 0.47], root: [0.28, 0.36], swe: [0.49, 0.47], reviewer: [0.73, 0.47], tasks: [0.355, 0.86], feedback: [0.61, 0.86] },
  beside: { root: [0.1, 0.36], swe: [0.27, 0.47], reviewer: [0.45, 0.47], tasks: [0.17, 0.86], feedback: [0.36, 0.86], docs: [0.57, 0.12], researcher: [0.7, 0.47], critic: [0.9, 0.47] },
  bends: { wire: -0.05, next: 0, docs: 0 },
}
const TALL = {
  alone: { root: [0.5, 0.25], tasks: [0.5, 0.46], swe: [0.2, 0.61], reviewer: [0.8, 0.61], feedback: [0.5, 0.83], tester: [0.83, 0.34] },
  beside: { root: [0.4, 0.22], tasks: [0.4, 0.4], swe: [0.15, 0.49], reviewer: [0.6, 0.51], feedback: [0.38, 0.66], docs: [0.87, 0.64], researcher: [0.72, 0.8], critic: [0.22, 0.835] },
  bends: { wire: -0.12, next: 0.1, docs: 0.16 },
}

/** Moves the team to its places in `spots`. */
const gather = (w, spots) => ['root', 'tasks', 'swe', 'reviewer', 'feedback'].forEach((id) => w.move(id, spots[id]))

const team = ({ alone, bends }) => (w) => {
  w.creature('root', alone.root, { body: LEAD, land: true })
  w.creature('swe', alone.swe, { body: WORKER })
  w.creature('reviewer', alone.reviewer, { body: WORKER, flip: true })
  w.channel('tasks', alone.tasks)
  w.channel('feedback', alone.feedback)
  w.edge('root', 'tasks', 'send')
  w.edge('tasks', 'swe', 'listen')
  w.edge('swe', 'reviewer', 'wire', { bend: bends.wire })
  w.edge('reviewer', 'feedback', 'send')
  w.edge('feedback', 'swe', 'listen')
}

/** A scene lasts 8 to 16 seconds. `t` gives the words. */
export function story(tall, t) {
  const at = tall ? TALL : WIDE
  const { alone, beside, bends } = at
  const state = (id, value) => (w) => w.state(id, value)
  const rest = (act = () => {}) => change(act, 0.5)
  return [
    scene(t('scene.work'), [
      along((w) => { team(at)(w); w.state('root', 'working') }, says('root', t('say.ask'), t('you'))),
      sends('root', 'tasks'),
      along((w) => { w.state('swe', 'working'); w.state('root', 'idle') }, wires('swe', 'reviewer')),
      along((w) => { w.state('reviewer', 'working'); w.state('swe', 'idle') }, says('reviewer', t('say.no'))),
      sends('reviewer', 'feedback'),
    ], { call: 'send_channel' }),
    scene(t('scene.spawn'), [
      rest((w) => { w.state('swe', 'working'); w.state('reviewer', 'idle') }),
      along(state('root', 'working'), says('root', t('say.more'))),
      change((w) => {
        w.creature('tester', alone.tester, { from: 'root', body: WORKER, flip: tall })
        w.edge('root', 'tester', 'parent')
      }),
      change((w) => w.edge('tasks', 'tester', 'listen', { bend: bends.next }), GROW + 0.7),
      sends('root', 'tasks'),
    ], { call: 'group_add_node' }),
    scene(t('scene.leave'), [
      change((w) => { w.state('tester', 'working'); w.state('root', 'idle') }, 1.2),
      says('tester', t('say.tested')),
      change(state('tester', 'idle'), 1),
      change((w) => { w.move('tester', alone.root); w.cut('tester') }, GROW + LOOK),
    ], { call: 'group_remove_node' }),
    scene(t('scene.join'), [
      change((w) => {
        gather(w, beside)
        w.creature('researcher', beside.researcher, { body: { ...WORKER, subagents: 2 }, state: 'working', flip: tall })
        w.creature('critic', beside.critic, { body: WORKER, flip: !tall })
        w.edge('researcher', 'critic', 'wire', { bend: tall ? -0.1 : -0.05 })
      }, GROW + LOOK),
      change((w) => {
        w.channel('docs', beside.docs)
        w.edge('root', 'docs', 'both', { bend: bends.docs })
        w.edge('researcher', 'docs', 'both')
      }),
      along(state('root', 'working'), says('root', t('say.which'))),
      sends('root', 'docs'),
    ], { call: 'group_channel wire' }),
    scene(t('scene.part'), [
      says('researcher', t('say.rfc')),
      sends('researcher', 'docs'),
      change((w) => w.cut('docs')),
      change((w) => { w.cut('researcher'); w.cut('critic'); gather(w, alone); w.state('swe', 'idle') }),
      along(state('root', 'waiting'), says('root', t('say.done'))),
    ], { call: 'group_channel delete' }),
  ]
}
