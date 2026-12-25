import { useNotificationsStore } from "@/features/attention/store/notifications"
import { buddingAPI } from "@/features/budding/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

/** `giveBack(sessionId, bud)`: the bud writes down what its original should know, and leaves. */
export function useGiveBack() {
  const { t } = useI18n()
  const notify = useNotificationsStore()

  return async function giveBack(sessionId, bud) {
    try {
      const { name: of } = await buddingAPI.giveBack(sessionId, bud.creature_id || bud.id)
      notify.push({ title: t("budding.givesBack", { name: bud.name, of }) })
      return true
    } catch (error) {
      notify.push({ level: "error", title: bud.name, body: apiErrorDetail(error) })
      return false
    }
  }
}
