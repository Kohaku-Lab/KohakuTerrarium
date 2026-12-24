/** Whether a session can start in a project from here. */

import { isRemoteProject } from "@/features/shell/store/projects"

/**
 * Why a new session cannot start in `project` from here ("" when it can): its
 * folder is gone, or it lives on another node.
 */
export function newHereBlocker(project, t) {
  if (project?.exists === false) return t("lab.rail.projects.newHereMissing")
  if (isRemoteProject(project)) return t("lab.rail.projects.newHereRemote", { node: project.node })
  return ""
}
