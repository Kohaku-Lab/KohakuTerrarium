/** How the pages call a machine. */

import { placeLabel, placeOf } from "@/platform/api/placeNode"
import { useHostsStore } from "@/platform/hosts/hosts"
import { besideServer } from "@/platform/hosts/sameComputer"

const HOST_NODE = "_host"

/**
 * Its own name; the computer that runs KT is this computer, or this server seen from another.
 * The node of a place where only tools work is called like the place.
 */
export function machineName(nodeId, t) {
  if (placeOf(nodeId)) return placeLabel(nodeId)
  if (nodeId !== HOST_NODE) return nodeId
  return t(besideServer(useHostsStore().activeHost) ? "hosts.thisComputer" : "hosts.thisServer")
}
