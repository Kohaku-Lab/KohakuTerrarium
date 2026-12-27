/**
 * Rows of a project's menu, in the shape the native menu draws
 * (`{ id, label, enabled?, hint? }` or `{ separator: true }`).
 */

import { newHereBlocker } from "@/state/sessions/projects/newHere"
import { isRemoteProject } from "@/state/sessions/projects/projects"
import { isInPhoneFiles } from "@/features/files/phoneFiles"

export function projectMenuItems(project, t) {
  const blocker = newHereBlocker(project, t)
  const items = [
    { id: "new-session", label: t("lab.rail.projects.newHere"), enabled: !blocker, hint: blocker },
    { id: "open-history", label: t("lab.rail.projects.openHistory") },
    { id: "servers", label: t("lab.rail.projects.servers", { n: project.mcp_servers || 0 }) },
    ...(!isRemoteProject(project) && isInPhoneFiles(project.path)
      ? [{ id: "phone-files", label: t("phoneFiles.open") }]
      : []),
    { separator: true },
    { id: "rename", label: t("lab.rail.projects.rename") },
    project.pinned
      ? { id: "unpin", label: t("lab.rail.projects.unpin") }
      : { id: "pin", label: t("lab.rail.projects.pin") },
    project.hidden
      ? { id: "unhide", label: t("lab.rail.projects.unhide") }
      : { id: "hide", label: t("lab.rail.projects.hide") },
  ]
  const forget = "mcp_servers" in project ? "forgetWithServers" : "forget"
  if (project.saved) items.push({ id: "forget", label: t(`lab.rail.projects.${forget}`) })
  return items
}
