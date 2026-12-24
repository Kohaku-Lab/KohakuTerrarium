import { ElMessage } from "element-plus"
import { nextTick, onMounted, ref, watch } from "vue"

import { placeInRow, showPlace } from "@/features/history/viewer/placeInRow"
import { callOf, saidAt } from "@/features/room/model/rows"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * Go to the place in a saved conversation that `chat.landing` names, `{ tab, said }` with
 * `said` as Find sets it, once the history of the shown `tabKey` is there. `openAt(find)` brings
 * the row that `find()` returns into the view `viewportEl`, reading back for it; `hasOlder` tells
 * whether there is more to read.
 */
export function useLanding({ chat, tabKey, openAt, viewportEl, hasOlder }) {
  const { t } = useI18n()
  const mounted = ref(false)
  // The view goes to where the reader was before, then to the landing.
  onMounted(() => nextTick(() => nextTick(() => (mounted.value = true))))

  watch(
    () => {
      const landing = mounted.value && chat.landing
      const here = landing?.tab === tabKey.value && chat.historyPageByTab?.[landing.tab]
      return here?.initialized && landing.said ? landing : null
    },
    async (landing) => {
      if (!landing) return
      chat.landing = null
      const { tab, said } = landing
      const find = () => saidAt(chat.messagesByTab[tab] || [], said, hasOlder.value)
      const row = await openAt(find).catch(() => null)
      if (tabKey.value !== tab) return
      if (!row) return void ElMessage.info(t("sessionViewer.find.notShown"))
      const view = viewportEl.value
      const drawn = view?.querySelector(`[data-message-key="${CSS.escape(String(row.id))}"]`)
      if (!drawn) return
      const callId = said.tool ? callOf(row, said).call?.id : ""
      const place = placeInRow(drawn, { ...said, callId })
      if (place) showPlace(view, place)
    },
    { flush: "post", immediate: true },
  )
}
