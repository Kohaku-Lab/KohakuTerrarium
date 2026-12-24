/** Asks before a program of another company is fetched. */

import { ElMessageBox } from "element-plus"

export const megabytes = (bytes) => Math.round(bytes / 1e6)

/** Whether the user agrees to fetch the program of a way. */
export async function agreesToDownload({ name, source, size }, t) {
  const text = t("remote.download.confirm", { name, source, size: megabytes(size) })
  const buttons = {
    confirmButtonText: t("remote.download"),
    cancelButtonText: t("common.cancel"),
  }
  try {
    await ElMessageBox.confirm(text, t("remote.download.title"), buttons)
    return true
  } catch {
    return false
  }
}
