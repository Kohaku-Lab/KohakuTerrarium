/** Saves what the user wrote in a pearl while its machine was away, once that is back. */

import { computed, watch } from "vue"
import { ElMessage } from "element-plus"

import { useI18n } from "@/platform/i18n/i18n"

/**
 * Save every draft of `pearls` that `waits` as soon as its creature is there;
 * `canSave(pearl)` tells whether its session takes changes. A newer version from
 * the machine is told, and the draft stays for the user to choose.
 */
export function saveWaitingDrafts(ctx, pearls, { tabOf, canSave }) {
  const { t } = useI18n()
  const isAway = (pearl) => !!ctx.chat.machineAwayAt?.(tabOf(pearl.creature))
  const due = computed(() =>
    pearls.pearls.filter((one) => pearls.drafts[one.key]?.waits && !isAway(one) && canSave(one)),
  )

  async function save(pearl) {
    pearls.setDraft(pearl.key, { waits: false })
    try {
      await pearls.saveDraft(pearl)
    } catch (error) {
      if (isAway(pearl)) return pearls.setDraft(pearl.key, { waits: true })
      const { latest } = pearls.find(pearl.creature, pearl.pearl_id) || pearl
      if (error?.response?.status === 409) {
        const key = latest.made_by === "user" ? "pearl.newerYours" : "pearl.newer"
        ElMessage.warning(t(key, { n: latest.number, name: pearl.creature }))
        return
      }
      const said = error?.response?.data?.detail || error?.message || String(error)
      ElMessage.error(t("pearl.saveFailed", { error: said }))
    }
  }

  watch(due, (rows) => rows.forEach(save), { immediate: true })
}
