/** Keeping a team or a creature of the graph as files; the shell gives the way to do it. */
const ways = {}

/** `saveTeam(session)` and `makeCreature(session, creature)`. */
export const keepWith = (given) => Object.assign(ways, given)

export const saveTeam = (session) => ways.saveTeam?.(session)
export const makeCreature = (session, creature) => ways.makeCreature?.(session, creature)
