import { inEditor, tellEditor } from "@/platform/desktop/vscode/editor"

/** Load the whole page again. */
export function reloadPage() {
  if (inEditor()) tellEditor("reload")
  else window.location.reload()
}
