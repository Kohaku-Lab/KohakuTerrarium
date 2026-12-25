/**
 * What is raised, as `raiseAPI` takes it: the folder of a creature as text, or a team as
 * `{ of: "teams", name, member }`.
 */

export const isTeam = (at) => at?.of === "teams"

/** The same text for the same creature or team, whichever member is open. */
export const keyOf = (at) => (isTeam(at) ? `teams/${at.name}` : String(at || ""))

/** The team in `at` as a whole, or the creature. */
export const wholeOf = (at) => (isTeam(at) ? { of: at.of, name: at.name } : at)
