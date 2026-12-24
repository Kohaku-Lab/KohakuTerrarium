/** One control that takes changes back: what is left and whether it works. */

import { computed, ref, watch } from "vue"

import { placesOf } from "@/features/chat/tools/change/changeHunks"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * `items()` gives `{change, call, only?}`. `undone` says that all of them are taken
 * back, so that `turn()` makes them again; else it takes back what is left. `report`
 * is told in words what stayed and why, or an empty text.
 */
export function useUndoing(host, items, report) {
  const { t } = useI18n()
  const busy = ref(false)

  const places = computed(() =>
    items().flatMap(({ change, only }) =>
      placesOf(change)
        .filter((n) => !only || only.includes(n))
        .map((n) => ({ change, n })),
    ),
  )
  const possible = computed(() => !!host?.able() && places.value.length > 0)
  const undone = computed(
    () => possible.value && places.value.every(({ change, n }) => host.isUndone(change, n)),
  )

  watch(possible, (can) => can && host.follow(), { immediate: true })

  async function turn() {
    if (busy.value) return
    busy.value = true
    report("")
    try {
      const { refused } = await host.run(items(), { again: undone.value })
      const reasons = [...new Set(refused.map((one) => one.reason))]
      report(
        reasons
          .map((reason) => {
            const n = refused.filter((one) => one.reason === reason).length
            return t(`change.why.${reason}`, { n })
          })
          .join(" "),
      )
    } catch (err) {
      const { code, detail } = err?.response?.data || {}
      if (code === "away") return report(t("chat.file.away"))
      report(typeof detail === "string" ? detail : err?.message || String(err))
    } finally {
      busy.value = false
    }
  }

  return { busy, possible, undone, turn }
}
