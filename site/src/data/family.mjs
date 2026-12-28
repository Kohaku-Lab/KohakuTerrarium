/** Creatures of kt-biome and the example of the creature guide. `own` is what each did not inherit, `at` its place in the tree. */
const general = { tools: 17, triggers: 2, subagents: 2 }

export default {
  general: { parts: general, at: [0, 1.5] },
  swe: {
    base: 'general',
    parts: general,
    own: { prompt: true, model: true },
    at: [1, 1.5],
  },
  researcher: {
    base: 'general',
    parts: general,
    own: { prompt: true },
    at: [1, 0],
  },
  root: {
    base: 'general',
    parts: { tools: 3, triggers: 0, subagents: 0, privileged: true },
    own: { prompt: true, tools: 3 },
    at: [1, 3],
  },
  reviewer: {
    base: 'swe',
    parts: general,
    own: { prompt: true },
    at: [2, 0.9],
  },
  'my-swe': {
    base: 'swe',
    parts: { ...general, tools: 18 },
    own: { tools: 1 },
    at: [2, 2.1],
  },
}
