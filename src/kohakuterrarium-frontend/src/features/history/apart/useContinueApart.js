import { ElMessage } from "element-plus"
import { provide, ref } from "vue"

import { CONTINUE_APART } from "@/features/chat/message/messageActions"
import { useInstancesStore } from "@/features/shell/store/instances"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { sessionAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Lets the answers of the chat below go on in a new session: a copy of the saved session
 * `getName()` up to that answer, which is opened and leaves the first one as it is. There
 * is no such button while `getName()` is "".
 */
export function provideContinueApart(getName) {
  const { t } = useI18n()
  const tabs = useTabsStore()
  const instances = useInstancesStore()
  const busy = ref(false)

  async function from(place) {
    const saved = getName()
    if (busy.value || !saved) return
    busy.value = true
    try {
      const { name } = await sessionAPI.forkAfter(saved, place)
      const id = await tabs.createSession({ kind: "resume", sessionName: name, attachMode: "chat" })
      if (id) {
        await instances.fetchAll()
        ElMessage.success(t("chat.row.apartDone"))
      }
    } catch (err) {
      ElMessage.error(t("chat.row.apartFailed", { message: apiErrorDetail(err) }))
    } finally {
      busy.value = false
    }
  }

  provide(CONTINUE_APART, { offered: () => Boolean(getName()), busy, from })
}
