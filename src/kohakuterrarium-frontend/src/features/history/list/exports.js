/** The files a saved session can be given to somebody as, by the names of the menu entries. */

import { sessionAPI } from "@/platform/api/api"
import { downloadUrl } from "@/platform/links/imageLightbox"

export const EXPORTS = [
  { id: "export-file", icon: "i-carbon-document-export", text: "history.exportFile" },
  { id: "export-html", icon: "i-carbon-html", text: "history.exportHtml" },
  { id: "export-md", icon: "i-carbon-document", text: "history.exportMarkdown" },
]

/** Download the session kept as `name` as the entry `id` says; the server names the file. */
export function exportSession(name, id) {
  const format = id.slice("export-".length)
  const url = format === "file" ? sessionAPI.wholeFileUrl(name) : sessionAPI.exportUrl(name, format)
  return downloadUrl(url, "")
}
