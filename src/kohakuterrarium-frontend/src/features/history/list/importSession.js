/** Take a session file that somebody gave the user into History, and open it there. */

import { ElMessage } from "element-plus"

import { openSaved } from "@/features/history/list/openSaved"
import { sessionAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"

/** The file the user picks, or null; a session file or the archive of one with its pictures. */
function pickFile() {
  return new Promise((resolve) => {
    const input = document.createElement("input")
    input.type = "file"
    input.dataset.test = "history-import-file"
    input.style.display = "none"
    const done = (file) => {
      input.remove()
      resolve(file)
    }
    input.addEventListener("change", () => done(input.files?.[0] || null), { once: true })
    input.addEventListener("cancel", () => done(null), { once: true })
    document.body.appendChild(input)
    input.click()
  })
}

/** Resolves to whether a session was added; says itself when the file is none. */
export async function importSession(t) {
  const file = await pickFile()
  if (!file) return false
  try {
    const { name } = await sessionAPI.importFile(file)
    const label = file.name.replace(/\.(zip|kohakutr.*)$/i, "")
    ElMessage.success(t("history.imported", { name: label }))
    openSaved({ key: name, label })
    return true
  } catch (err) {
    ElMessage.error(t("history.importFailed", { message: apiErrorDetail(err) }))
    return false
  }
}
