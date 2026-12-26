/** Whether a session can start in a project from here. */

import { useClusterStore } from "@/state/machines/cluster"
import { machineName } from "@/state/machines/machineName"

/**
 * Why a new session cannot start in `project` from here ("" when it can): its
 * folder is gone, or its machine is away.
 */
export function newHereBlocker(project, t) {
  if (project?.exists === false) return t("lab.rail.projects.newHereMissing")
  if (!useClusterStore().isThere(project?.node))
    return t("machine.away", { machine: machineName(project.node, t) })
  return ""
}
