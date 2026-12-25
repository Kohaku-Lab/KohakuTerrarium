/** Giving another person of this server a copy, by their user name. */

import { ElMessage, ElMessageBox } from "element-plus"

import { pearlsAPI } from "@/features/canvas/store/pearlsApi"
import api from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useAuthStore } from "@/platform/hosts/auth"

/** Whether there are other people here to give something to. */
export function canGive() {
  const auth = useAuthStore()
  return auth.multiUserEnabled && !!auth.currentUser
}

function whyNot(error, name, t) {
  if (error?.response?.data?.detail?.error === "no_such_person") return t("give.nobody", { name })
  return t("give.failed", { error: apiErrorDetail(error) })
}

/** Ask for a name until `give(name)` took one or the user goes away; the question stays open meanwhile. */
async function askWhom(t, kind, give) {
  let given = null
  async function beforeClose(action, box, done) {
    if (box.confirmButtonLoading) return
    if (action !== "confirm") return done()
    const name = box.inputValue.trim()
    box.confirmButtonLoading = true
    try {
      given = await give(name)
      done()
    } catch (error) {
      box.editorErrorMessage = whyNot(error, name, t)
      box.validateError = true
    } finally {
      box.confirmButtonLoading = false
    }
  }
  try {
    await ElMessageBox.prompt(t(`give.${kind}.message`), t(`give.${kind}.title`), {
      confirmButtonText: t("give.send"),
      cancelButtonText: t("common.cancel"),
      inputValidator: (value) => !!value?.trim(),
      inputErrorMessage: " ",
      beforeClose,
    })
  } catch {
    return false
  }
  const done = t("give.done", { name: given.to })
  if (given.away)
    ElMessage.warning({
      message: `${done} ${t("give.away", { machine: given.away })}`,
      duration: 10000,
      showClose: true,
    })
  else ElMessage.success(done)
  return true
}

/** Give a copy of the saved session `name`, as it is now. */
export const giveSession = (t, name) =>
  askWhom(t, "session", async (to) => {
    const url = `/sessions/${encodeURIComponent(name)}/give`
    return (await api.post(url, { to }, { timeout: 0 })).data
  })

/** Give a copy of the newest version of a pearl; `find()` is its saved `{session, creature, pearl}`. */
export const givePearl = (t, find) =>
  askWhom(t, "pearl", async (to) => pearlsAPI.give(await find(), to))
