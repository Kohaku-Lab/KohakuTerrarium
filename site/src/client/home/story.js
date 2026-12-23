/** The story of the front page in five scenes: one session, and for one question a second one beside it. */
import { GROW, LOOK, along, change, reading, says, scene, sends, wires } from '../../graph/beats.js'

export const LEVEL = { wide: 0.37, tall: 0.375 }
const LEAD = { tools: 3, privileged: true }
const WORKER = { tools: 18, triggers: 2 }

/** Where everybody is: alone in the middle, and beside a second jar. */
const WIDE = {
  alone: { root: [0.5, 0.24], tasks: [0.5, 0.52], swe: [0.31, 0.69], reviewer: [0.69, 0.69], feedback: [0.5, 0.9], tester: [0.74, 0.33] },
  beside: { root: [0.31, 0.24], tasks: [0.31, 0.52], swe: [0.15, 0.69], reviewer: [0.47, 0.69], feedback: [0.31, 0.9], docs: [0.57, 0.2], researcher: [0.76, 0.42], critic: [0.9, 0.74] },
  bends: { wire: -0.1, next: 0.12, docs: 0 },
}
const TALL = {
  alone: { root: [0.5, 0.25], tasks: [0.5, 0.46], swe: [0.2, 0.61], reviewer: [0.8, 0.61], feedback: [0.5, 0.83], tester: [0.83, 0.34] },
  beside: { root: [0.4, 0.22], tasks: [0.4, 0.4], swe: [0.15, 0.49], reviewer: [0.6, 0.51], feedback: [0.38, 0.66], docs: [0.87, 0.64], researcher: [0.72, 0.81], critic: [0.22, 0.85] },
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

/** Ends as it begins, so that the loop has no seam. `t` gives the words. */
export function story(tall, t) {
  const at = tall ? TALL : WIDE
  const { alone, beside, bends } = at
  const state = (id, value) => (w) => w.state(id, value)
  const title = (key, act = () => {}) => change(act, reading(t(key)) + 1)
  return [
    scene(t('scene.work'), [
      title('scene.work', team(at)),
      along(state('root', 'working'), says('root', t('say.ask'), t('you'))),
      sends('root', 'tasks'),
      along((w) => { w.state('swe', 'working'); w.state('root', 'idle') }, says('swe', t('say.swe'))),
      wires('swe', 'reviewer'),
      along((w) => { w.state('reviewer', 'working'); w.state('swe', 'idle') }, says('reviewer', t('say.no'))),
      sends('reviewer', 'feedback'),
      change((w) => { w.state('swe', 'working'); w.state('reviewer', 'idle') }),
    ], { call: 'send_channel' }),
    scene(t('scene.spawn'), [
      title('scene.spawn'),
      along(state('root', 'working'), says('root', t('say.more'))),
      change((w) => {
        w.creature('tester', alone.tester, { from: 'root', body: WORKER, flip: true })
        w.edge('root', 'tester', 'parent')
      }),
      change((w) => w.edge('tasks', 'tester', 'listen', { bend: bends.next })),
      sends('root', 'tasks'),
      change((w) => { w.state('tester', 'working'); w.state('root', 'idle') }),
    ], { call: 'group_add_node' }),
    scene(t('scene.leave'), [
      title('scene.leave'),
      says('tester', t('say.tested')),
      change(state('tester', 'idle'), 1.2),
      change((w) => { w.move('tester', alone.root); w.cut('tester') }, GROW + LOOK),
    ], { call: 'group_remove_node' }),
    scene(t('scene.join'), [
      title('scene.join'),
      along(state('root', 'working'), says('root', t('say.which'))),
      change((w) => gather(w, beside), 2.2),
      change((w) => {
        w.creature('researcher', beside.researcher, { body: { ...WORKER, subagents: 2 }, state: 'working', flip: true })
        w.creature('critic', beside.critic, { body: WORKER, flip: !tall })
        w.edge('researcher', 'critic', 'wire', { bend: tall ? -0.1 : 0.1 })
      }, GROW + LOOK),
      change((w) => {
        w.channel('docs', beside.docs)
        w.edge('root', 'docs', 'both', { bend: bends.docs })
        w.edge('researcher', 'docs', 'both')
      }, GROW + LOOK),
      sends('root', 'docs'),
      along(state('root', 'idle'), says('researcher', t('say.rfc'))),
      sends('researcher', 'docs'),
    ], { call: 'group_channel wire' }),
    scene(t('scene.part'), [
      title('scene.part', state('root', 'working')),
      change((w) => w.cut('docs'), GROW + LOOK),
      change((w) => { w.cut('researcher'); w.cut('critic') }, GROW + 0.7),
      change((w) => gather(w, alone), 2.4),
      along((w) => { w.state('swe', 'idle'); w.state('root', 'waiting') }, says('root', t('say.done'))),
      along(state('root', 'working'), says('root', t('say.yes'), t('you'))),
      change(state('root', 'idle')),
    ], { call: 'group_channel delete' }),
  ]
}
