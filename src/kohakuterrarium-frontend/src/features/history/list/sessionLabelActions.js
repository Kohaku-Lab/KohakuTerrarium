/**
 * Ask for and save a saved session's name or one-line summary, or have the
 * summary written again. Each resolves true when something was saved.
 */

import { ElMessage } from "element-plus"

import { ElMessageBox } from "@/design/dialog/questions"
import { sessionAPI } from "@/platform/api/api"
import { loadPart } from "@/platform/pageVersion/lazyView"
import { useProjectsStore } from "@/state/sessions/projects/projects"

function failure(t, err) {
  ElMessage.error(err?.response?.data?.detail || err?.message || String(err))
  return false
}

/** `entry` is the menu entry that led here; without its dots it is the title. */
async function ask(t, message, entry, value) {
  try {
    const { value: text } = await ElMessageBox.prompt(message, entry.replace(/…$/, ""), {
      inputValue: value || "",
      confirmButtonText: t("common.save"),
      cancelButtonText: t("common.cancel"),
    })
    return text ?? ""
  } catch {
    return null
  }
}

export async function renameSession(t, key, current) {
  const text = await ask(t, t("lab.history.renamePrompt"), t("lab.history.rename"), current)
  if (text === null) return false
  try {
    if (!(await useProjectsStore().renameSession(key, text))) return false
    ElMessage.success(t("lab.history.saved"))
    return true
  } catch (err) {
    return failure(t, err)
  }
}

export async function editSummary(t, key, current) {
  const text = await ask(t, t("lab.history.summaryPrompt"), t("lab.history.editSummary"), current)
  if (text === null) return false
  try {
    await sessionAPI.setSummaryText(key, text)
    ElMessage.success(t("lab.history.saved"))
    return true
  } catch (err) {
    return failure(t, err)
  }
}

export async function regenerateSummary(t, key) {
  try {
    const { failed } = (await sessionAPI.refreshSummary(key)) || {}
    if (failed) {
      const { saidOfService } = await loadPart(
        () => import("@/features/chat/message/refused/refusedTool.js"),
      )
      const why = saidOfService(t, failed) || failed
      const message = `${t("lab.history.summaryRefused")}\n${why}`
      ElMessage.warning({ message, duration: 8000, customClass: "whitespace-pre-line" })
    }
    return true
  } catch (err) {
    return failure(t, err)
  }
}
