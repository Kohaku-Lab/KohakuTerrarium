/** One piece of work, by five creatures: when each lived and worked, and who wrote to whom. Times have no unit. */
export const LENGTH = 36

const WORKER = { tools: 18, triggers: 2 }

export const lives = [
  { id: 'swe', lane: 0, from: 4, to: 32.5, body: WORKER, by: 'root', work: [[7.4, 11], [14, 17], [26, 28.4]] },
  { id: 'root', lane: 1, from: 1, to: 35, body: { tools: 3, privileged: true }, work: [[1.6, 7], [17.4, 20.6], [23.4, 26], [31, 33]] },
  { id: 'reviewer', lane: 2, from: 5.2, to: 32, body: WORKER, by: 'root', work: [[11.6, 13.4], [29, 30.6]] },
  { id: 'researcher', lane: 3.35, from: 2.4, to: 35, body: WORKER, work: [[2.8, 9], [13, 15.6], [21, 23]] },
  { id: 'critic', lane: 4.35, from: 3, to: 35, body: WORKER, work: [[9.6, 12.4], [27, 29]] },
]

export const letters = [
  { at: 7, from: 'root', to: 'swe', name: '#tasks' },
  { at: 11.2, from: 'swe', to: 'reviewer', wire: true },
  { at: 13.6, from: 'reviewer', to: 'swe', name: '#feedback' },
  { at: 9.3, from: 'researcher', to: 'critic', wire: true },
  { at: 12.6, from: 'critic', to: 'researcher', name: '#notes' },
  { at: 20.8, from: 'root', to: 'researcher', name: '#docs' },
  { at: 23.2, from: 'researcher', to: 'root' },
  { at: 26, from: 'root', to: 'swe', name: '#tasks' },
  { at: 28.7, from: 'swe', to: 'reviewer', wire: true },
  { at: 30.8, from: 'reviewer', to: 'root', name: '#results' },
]

/** While these two jars are one. */
export const joined = [19, 25]

export const marks = [[1, 'one'], [4.6, 'two'], [19, 'join'], [25, 'part'], [32.4, 'leave']]
