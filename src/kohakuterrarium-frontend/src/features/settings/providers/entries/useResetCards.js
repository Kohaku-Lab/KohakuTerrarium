import { onBeforeUnmount, ref } from "vue"
import { ElMessage, ElMessageBox } from "element-plus"

import { formatDateTime } from "@/features/settings/account/usageFormat"
import { settingsAPI } from "@/platform/api/api"
import { useI18n } from "@/platform/i18n/i18n"
import { sentences } from "@/platform/i18n/sentences"

const OUTCOMES = {
  used: ["success", "providers.cards.used"],
  gone: ["warning", "providers.cards.gone"],
  unavailable: ["error", "providers.cards.unavailable"],
  unknown: ["warning", "providers.cards.unknown"],
}

/**
 * Uses up a reset card of a subscription, after a question. `provider` and `node` are getters,
 * `refresh` asks again what is left. `usingId` is the id of the card that is being used.
 */
export function useResetCards(provider, node, refresh) {
  const { t } = useI18n()
  const usingId = ref("")
  let asking = false
  let closed = false
  // The question belongs to its row and goes with it.
  onBeforeUnmount(() => {
    closed = true
    if (asking) ElMessageBox.close()
  })

  async function agreed({ kind, expires_at: until }) {
    const expiry = formatDateTime(until, "compact")
    const question = sentences(
      t(`providers.cards.ask.${kind}`),
      expiry && t("providers.cards.ask.expiry", { value: expiry }),
      t("providers.cards.ask.final"),
    )
    asking = true
    try {
      await ElMessageBox.confirm(question, t(`providers.cards.${kind}`), {
        type: "warning",
        confirmButtonText: t("providers.cards.use"),
        cancelButtonText: t("common.cancel"),
      })
      return true
    } catch {
      return false
    } finally {
      asking = false
    }
  }

  function tell({ outcome, message }) {
    const [kind, words] = OUTCOMES[outcome] || [
      "error",
      message ? "providers.cards.refusedWith" : "providers.cards.refused",
    ]
    ElMessage[kind](t(words, { message }))
  }

  async function use(card) {
    if (usingId.value) return
    const [name, at] = [provider(), node()]
    const elsewhere = () => closed || node() !== at || provider() !== name
    usingId.value = card.id
    try {
      if (!(await agreed(card)) || elsewhere()) return
      // Without an answer of KT nothing is known of the card.
      const failed = ({ response }) => ({ outcome: response?.status < 500 ? "refused" : "unknown" })
      const answer = await settingsAPI.useResetCard(name, card.id, at).catch(failed)
      if (elsewhere()) return
      tell(answer)
      await refresh()
    } finally {
      usingId.value = ""
    }
  }
  return { usingId, use }
}
