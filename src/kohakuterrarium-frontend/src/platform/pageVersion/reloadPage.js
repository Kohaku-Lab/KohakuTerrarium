import { inEditor, tellEditor } from "@/platform/desktop/vscode/editor"
import { leavePage } from "@/platform/navigation/touchHistory"

/** Load the whole page again. */
export function reloadPage() {
  if (inEditor()) tellEditor("reload")
  else leavePage(() => window.location.reload())
}
