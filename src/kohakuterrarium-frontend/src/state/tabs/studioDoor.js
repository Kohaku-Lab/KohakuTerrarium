/** The ways into Studio for the parts of the page below it. The shell gives them. */

import { shallowRef } from "vue"

const ways = {}

/** The link from a creature that runs to its files; null until the shell gives it. Its props are `creature` and `icon`. */
export const studioLink = shallowRef(null)

/** `given` has the four ways below, and `link`. */
export function openStudioWith({ link, ...given }) {
  studioLink.value = link
  Object.assign(ways, given)
}

/** Open `target` (a folder or "@") in Studio. */
export const openWorkspace = (target) => ways.openWorkspace?.(target)

/** Show a creature in Studio; resolves to whether its `workspace` could be opened. */
export const openCreatureInStudio = async (place) => (await ways.openCreature?.(place)) ?? false

/** Keep the team of `session` as a terrarium. */
export const saveTeam = (session) => ways.saveTeam?.(session)

/** Keep `creature` of `session` as one of Studio. */
export const makeCreature = (session, creature) => ways.makeCreature?.(session, creature)

/** The project folder and the name of a creature whose files are in `folder`; null for another place. */
export function placeIn({ folder }) {
  const [, workspace, name] = /^(.*?)[\\/]creatures[\\/]([^\\/]+)[\\/]?$/.exec(folder) || []
  return workspace ? { workspace, name } : null
}
