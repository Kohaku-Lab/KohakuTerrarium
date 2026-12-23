/** The story of the front page in five scenes: one session, and for one question a second one beside it. */
import { GROW, LOOK, along, change, says, scene, sends, wires } from '../../graph/beats.js'

export const LEVEL = { wide: 0.42, own: 0.18, tall: 0.285 }
const LEAD = { tools: 3, privileged: true }
const WORKER = { tools: 18, triggers: 2 }

/** Where everybody is: alone, with one creature more, and in line with a second jar. A wide stage reads as one row from left to right, a narrow one as a zigzag from the top left. */
const ROW = 0.462
const UNDER = 0.665
const WIDE = {
  alone: { root: [0.0745, ROW], tasks: [0.287, ROW], swe: [0.5, ROW], feedback: [0.713, UNDER], reviewer: [0.9255, ROW] },
  grown: { root: [0.0745, ROW], tasks: [0.216, ROW], swe: [0.358, ROW], feedback: [0.5, UNDER], reviewer: [0.642, ROW], tester: [0.9255, ROW] },
  beside: { root: [0.0745, ROW], tasks: [0.1855, ROW], swe: [0.2965, ROW], feedback: [0.4075, UNDER], reviewer: [0.5185, ROW], docs: [0.6295, ROW], researcher: [0.7405, ROW], critic: [0.9255, ROW] },
  bends: { wire: 0.05, child: 0.1, answer: 0.1, next: 0 },
}
const ZIGZAG = { root: [0.2, 0.2], tasks: [0.6, 0.18], swe: [0.77, 0.335], feedback: [0.51, 0.555], reviewer: [0.22, 0.48], tester: [0.77, 0.67], docs: [0.42, 0.665], researcher: [0.77, 0.67], critic: [0.22, 0.81] }
/** Three alone take the whole height of a narrow stage. */
const TALL = { alone: { root: [0.2, 0.2], tasks: [0.6, 0.19], swe: [0.77, 0.43], feedback: [0.55, 0.74], reviewer: [0.22, 0.69] }, grown: ZIGZAG, beside: ZIGZAG, bends: { wire: 0.06, child: -0.3, answer: 0.1, next: 0 } }

/** Moves the team to its places in `spots`. */
const gather = (w, spots) => ['root', 'tasks', 'swe', 'reviewer', 'feedback'].forEach((id) => w.move(id, spots[id]))

const team = ({ alone, bends }, tall) => (w) => {
  w.creature('root', alone.root, { body: LEAD, land: true })
  w.creature('swe', alone.swe, { body: WORKER, flip: tall })
  w.creature('reviewer', alone.reviewer, { body: WORKER, flip: !tall })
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
  const { alone, grown, beside, bends } = at
  const state = (id, value) => (w) => w.state(id, value)
  return [
    scene(t('scene.work'), [
      along((w) => { team(at, tall)(w); w.state('root', 'working') }, says('root', t('say.ask'), t('you'))),
      sends('root', 'tasks'),
      along((w) => { w.state('swe', 'working'); w.state('root', 'idle') }, wires('swe', 'reviewer')),
      along((w) => { w.state('reviewer', 'working'); w.state('swe', 'idle') }, says('reviewer', t('say.no'))),
      sends('reviewer', 'feedback'),
    ], { call: 'send_channel' }),
    scene(t('scene.spawn'), [
      along(state('swe', 'working'), wires('swe', 'reviewer')),
      along(state('swe', 'idle'), says('reviewer', t('say.more'))),
      change((w) => {
        gather(w, grown)
        w.creature('tester', grown.tester, { from: 'reviewer', body: WORKER, flip: true })
        w.edge('reviewer', 'tester', 'parent', { bend: bends.child })
      }),
      change((w) => w.edge('tester', 'reviewer', 'wire', { bend: bends.answer }), GROW + 0.7),
    ], { call: 'group_add_node' }),
    scene(t('scene.leave'), [
      change((w) => { w.state('tester', 'working'); w.state('reviewer', 'idle') }, 1.2),
      says('tester', t('say.tested')),
      wires('tester', 'reviewer'),
      change((w) => { w.state('tester', 'idle'); w.state('reviewer', 'working') }, 1),
      change((w) => { w.move('tester', alone.reviewer); w.cut('tester'); gather(w, alone) }, GROW + LOOK),
    ], { call: 'group_remove_node' }),
    scene(t('scene.join'), [
      change((w) => {
        gather(w, beside)
        w.creature('researcher', beside.researcher, { body: { ...WORKER, subagents: 2 }, state: 'working', flip: tall })
        w.creature('critic', beside.critic, { body: WORKER, flip: !tall })
        w.edge('researcher', 'critic', 'wire', { bend: bends.next })
      }, GROW + LOOK),
      change((w) => {
        w.channel('docs', beside.docs)
        w.edge('reviewer', 'docs', 'both')
        w.edge('researcher', 'docs', 'both')
      }),
      says('reviewer', t('say.which')),
      sends('reviewer', 'docs'),
    ], { call: 'group_channel wire' }),
    scene(t('scene.part'), [
      says('researcher', t('say.rfc')),
      sends('researcher', 'docs'),
      change((w) => w.cut('docs')),
      change((w) => { w.cut('researcher'); w.cut('critic'); gather(w, alone); w.state('reviewer', 'idle') }),
      along(state('root', 'waiting'), says('root', t('say.done'))),
    ], { call: 'group_channel delete' }),
  ]
}
