import { THIS_SERVER } from "@/features/session/model/files/filesAt"
import { creaturePlace } from "@/features/session/model/files/reference/creaturePlace"
import { fullPath } from "@/features/session/touch/files/changes"
import { askEditor } from "@/platform/desktop/vscode/editor"

/** Open a file a conversation names in the VS Code around the page; false when it is not there to open. */
export async function openInEditor(ctx, { path, line, endLine, place, machine, scope }) {
  const { pwd, node } = creaturePlace(ctx, scope?.creature || "")
  if ((machine || node) !== THIS_SERVER) return false
  const [first = line, last = endLine] = place?.lines || []
  return askEditor("show-file", { path: fullPath(pwd, path), line: first, endLine: last })
}
