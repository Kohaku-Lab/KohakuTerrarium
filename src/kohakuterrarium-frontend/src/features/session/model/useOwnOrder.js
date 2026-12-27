import { ref } from "vue"
import { ElMessage } from "element-plus"

import { useDragOrder } from "@/design/dom/useDragOrder"
import { useV2T } from "@/platform/i18n/sessionTexts"
import { arrange, canArrange } from "@/state/sessions/members/ownOrder"

/**
 * A list of the session's creatures ("creatures") or channels ("channels") that the user arranges.
 * `rows()` are `{id, name}` as they stand. Gives what `useDragOrder` gives, and `said`: where a
 * row stands now, for a screen reader.
 */
export function useOwnOrder(ctx, kind, rows) {
  const t = useV2T()
  const said = ref("")

  async function reorder(ids, id) {
    const { name } = rows().find((row) => row.id === id)
    said.value = t("rail.moved", { name, n: ids.indexOf(id) + 1, total: ids.length })
    try {
      await arrange(ctx.instance.value, kind, ids, () => ctx.refresh())
    } catch (error) {
      ElMessage.error(error?.response?.data?.detail || error?.message || String(error))
    }
  }

  const drag = useDragOrder({
    ids: () => rows().map((row) => row.id),
    reorder,
    enabled: () => canArrange(ctx.instance.value),
  })
  return { ...drag, said }
}
