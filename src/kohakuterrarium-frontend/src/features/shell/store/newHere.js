/** Whether a session can start in a project from here. */

import { useClusterStore } from "@/features/cluster/store/cluster"

/**
 * Why a new session cannot start in `project` from here ("" when it can): its
 * folder is gone, or its machine is away.
 */
export function newHereBlocker(project, t) {
  if (project?.exists === false) return t("lab.rail.projects.newHereMissing")
  if (!useClusterStore().isThere(project?.node)) return t("machine.away", { machine: project.node })
  return ""
}
