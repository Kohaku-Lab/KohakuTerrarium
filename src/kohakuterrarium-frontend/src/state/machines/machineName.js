/** How the pages call a machine. */

import { useHostsStore } from "@/platform/hosts/hosts"
import { besideServer } from "@/platform/hosts/sameComputer"

const HOST_NODE = "_host"

/** Its own name; the computer that runs KT is this computer, or this server seen from another. */
export function machineName(nodeId, t) {
  if (nodeId !== HOST_NODE) return nodeId
  return t(besideServer(useHostsStore().activeHost) ? "hosts.thisComputer" : "hosts.thisServer")
}
