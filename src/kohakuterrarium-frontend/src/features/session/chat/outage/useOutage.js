import { computed, toValue } from "vue"
import { ElMessage } from "element-plus"

import { momentLabel } from "@/features/cluster/away/useMachineTexts"
import { creatureOfTab } from "@/features/session/model/phone/phoneModel"
import { terrariumAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * While the service of a model does not answer the creature of `tabKey`: the
 * `line` that says when it is asked again, "" otherwise, and the `actions`
 * beside it, to ask now, to give another model by `changeModel(tab)`, or to give up.
 */
export function useOutage(instance, tabKey, chat, changeModel) {
  const { t, locale } = useI18n()
  const told = computed(() => toValue(chat)?.outageByTab?.[toValue(tabKey)] || null)

  const line = computed(() => {
    if (!told.value) return ""
    const { service, at, try: nth, of, who } = told.value
    const time = momentLabel(Date.parse(at), locale.value)
    const says = who ? t("outage.lineOf", { service, who }) : t("outage.line", { service })
    const count = of ? t("outage.nth", { nth, of }) : t("outage.nthOnly", { nth })
    return `${says}${t("outage.again", { time, count })}`
  })

  async function tell(stop) {
    const name = creatureOfTab(toValue(instance), toValue(tabKey), toValue(chat)._rootSourceName)
    const creature = (toValue(instance)?.creatures || []).find((one) => one.name === name)
    if (!creature) return
    try {
      await terrariumAPI.outage(toValue(instance).session_id, creature.creature_id, { stop })
    } catch (err) {
      ElMessage.error(apiErrorDetail(err))
    }
  }

  const actions = computed(() => [
    { label: t("outage.now"), run: () => tell(false) },
    { label: t("outage.model"), run: () => changeModel(toValue(tabKey)) },
    { label: t("outage.stop"), run: () => tell(true) },
  ])
  return { line, actions }
}
