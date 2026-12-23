/** The story of the front page: five scenes with two sessions, for a wide and for a tall stage. */
import { t } from '../data.js'

export const LEVEL = { wide: 0.39, tall: 0.34 }
const LEAD = { tools: 3, privileged: true }
const WORKER = { tools: 18, triggers: 2 }

const WIDE = {
  root: [0.27, 0.235], swe: [0.09, 0.62], reviewer: [0.42, 0.62], tasks: [0.1, 0.31], feedback: [0.255, 0.9], tester: [0.255, 0.57],
  researcher: [0.68, 0.46], critic: [0.91, 0.55], notes: [0.775, 0.87], docs: [0.49, 0.26], wire: -0.24, extra: 0.05,
}
const TALL = {
  root: [0.47, 0.195], swe: [0.15, 0.46], reviewer: [0.72, 0.46], tasks: [0.13, 0.24], feedback: [0.43, 0.585], tester: [0.43, 0.42],
  researcher: [0.8, 0.75], critic: [0.24, 0.78], notes: [0.53, 0.92], docs: [0.88, 0.23], wire: -0.36, extra: 0.1,
}

export const places = (tall) => (name) => (tall ? TALL : WIDE)[name]

const team = (at) => (w) => {
  const left = at('researcher')[0] > at('critic')[0]
  w.creature('root', at('root'), { body: LEAD, land: true })
  w.creature('swe', at('swe'), { body: WORKER })
  w.creature('reviewer', at('reviewer'), { body: WORKER, flip: true })
  w.channel('tasks', at('tasks'))
  w.channel('feedback', at('feedback'))
  w.edge('root', 'tasks', 'send')
  w.edge('tasks', 'swe', 'listen')
  w.edge('swe', 'reviewer', 'wire', { bend: at('wire') })
  w.edge('reviewer', 'feedback', 'send')
  w.edge('feedback', 'swe', 'listen')
  w.creature('researcher', at('researcher'), { body: { ...WORKER, subagents: 2 }, state: 'working', flip: left })
  w.creature('critic', at('critic'), { body: WORKER, flip: !left })
  w.channel('notes', at('notes'))
  w.edge('researcher', 'critic', 'wire', { bend: left ? 0.1 : -0.1 })
  w.edge('critic', 'notes', 'send')
  w.edge('notes', 'researcher', 'listen')
}

/** Ends as it begins, so that the loop has no seam. */
export const story = (at) => [
  { name: t('scene.work'), call: 'send_channel', length: 9.4, steps: [
    [0, team(at)],
    [0.6, (w) => { w.say('root', t('say.ask'), 2.4, t('you')); w.state('root', 'working') }],
    [2, (w) => w.send('root', 'tasks')],
    [3.4, (w) => { w.state('swe', 'working'); w.state('root', 'idle'); w.say('swe', t('say.swe'), 1.8) }],
    [4, (w) => { w.parts('researcher', { subagents: 0 }); w.wire('researcher', 'critic'); w.state('researcher', 'idle') }],
    [4.4, (w) => w.parts('swe', { subagents: 1 })],
    [4.8, (w) => w.state('critic', 'working')],
    [5.6, (w) => { w.wire('swe', 'reviewer'); w.parts('swe', { subagents: 0 }); w.state('swe', 'idle') }],
    [6.2, (w) => { w.state('reviewer', 'working'); w.say('reviewer', t('say.no'), 2) }],
    [7.2, (w) => w.send('reviewer', 'feedback')],
    [7.8, (w) => { w.send('critic', 'notes'); w.state('critic', 'idle') }],
    [8.7, (w) => { w.state('swe', 'working'); w.state('reviewer', 'idle') }],
  ] },
  { name: t('scene.spawn'), call: 'group_spawn_child', length: 5.4, steps: [
    [0, (w) => { w.state('root', 'working'); w.say('root', t('say.more'), 1.6) }],
    [1.2, (w) => { w.creature('tester', at('tester'), { from: 'root', body: WORKER }); w.edge('root', 'tester', 'parent') }],
    [2, (w) => w.edge('tasks', 'tester', 'listen', { bend: at('extra') })],
    [3, (w) => w.send('root', 'tasks')],
    [4.5, (w) => { w.state('tester', 'working'); w.parts('researcher', { subagents: 2 }); w.state('researcher', 'working') }],
  ] },
  { name: t('scene.join'), call: 'group_channel wire', length: 8, steps: [
    [0, (w) => w.say('root', t('say.which'), 2.6)],
    [1.6, (w) => { w.channel('docs', at('docs')); w.edge('root', 'docs', 'both'); w.edge('researcher', 'docs', 'both') }],
    [3.4, (w) => w.send('root', 'docs')],
    [4.8, (w) => { w.state('root', 'idle'); w.say('researcher', t('say.rfc'), 2.2) }],
    [6, (w) => w.send('researcher', 'docs')],
    [7.5, (w) => w.state('root', 'working')],
  ] },
  { name: t('scene.part'), call: 'group_channel delete', length: 5, steps: [
    [0.2, (w) => { w.hush(); w.cut('docs') }],
    [1.8, (w) => w.send('root', 'tasks')],
    [3.2, (w) => { w.wire('swe', 'reviewer'); w.state('swe', 'idle') }],
    [4, (w) => w.state('reviewer', 'working')],
  ] },
  { name: t('scene.leave'), call: 'group_remove_node', length: 8, steps: [
    [0, (w) => { w.state('tester', 'idle'); w.say('tester', t('say.tested'), 1.8) }],
    [1.8, (w) => { w.move('tester', at('root')); w.cut('tester') }],
    [2.6, (w) => { w.state('reviewer', 'idle'); w.state('root', 'waiting'); w.say('root', t('say.done'), 2.4) }],
    [5.2, (w) => { w.say('root', t('say.yes'), 1.2, t('you')); w.state('root', 'working') }],
    [7.4, (w) => w.state('root', 'idle')],
  ] },
]
