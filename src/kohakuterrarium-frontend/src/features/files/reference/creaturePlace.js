/** Where a creature works, and a file as that creature names it. */

import { creatureNameFor } from "@/state/sessions/members/creatureKeys"
import { THIS_SERVER } from "@/features/files/filesAt"
import { fullPath, pathBelow } from "@/features/files/paths"

/** `{pwd, node}` of the creature of conversation `tab`; in a channel no folder is everyone's. */
export function creaturePlace(ctx, tab) {
  const instance = ctx.instance.value
  const home = instance?.files_node || instance?.home_node || THIS_SERVER
  if (tab?.startsWith("ch:")) return { pwd: "", node: home }
  const name = creatureNameFor(tab, ctx.chat._rootSourceName)
  const creature = instance?.creatures?.find((c) => c.name === name)
  return {
    pwd: creature?.pwd || instance?.pwd || "",
    node: creature?.files_node || creature?.home_node || home,
  }
}

/** `{path, machine}` for the creature at `place`: below its folder, and the machine only when it is not its own. */
export function namedFor({ pwd, node }, { path, machine }) {
  const elsewhere = !!machine && machine !== node
  const whole = fullPath(elsewhere ? "" : pwd, path)
  return elsewhere ? { path: whole, machine } : { path: pathBelow(pwd, whole) }
}
