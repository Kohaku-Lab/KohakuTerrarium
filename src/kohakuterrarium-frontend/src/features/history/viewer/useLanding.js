import { ElMessage } from "element-plus"
import { nextTick, onActivated, onDeactivated, onMounted, ref, watch } from "vue"

import { placeInRow, showPlace } from "@/features/history/viewer/placeInRow"
import { answeredRow, isOtherVersion } from "@/features/chat/room/answering/answered"
import { callOf, reaches, saidAt } from "@/features/chat/room/rows"
import { useI18n } from "@/platform/i18n/i18n"
import { useV2T } from "@/platform/i18n/sessionTexts"

/**
 * Go to the place in a saved conversation that `chat.landing` names, `{ tab, said }` with
 * `said` as Find sets it, or `{ tab, answered }`, the message that another one answers, once the history of the shown `tabKey` is there. `openAt(find, until)`
 * brings the row that `find()` returns into the view `viewportEl`, reading back for it; `hasOlder` tells
 * whether there is more to read. Returns whether it is on its way there.
 */
export function useLanding({ chat, tabKey, openAt, viewportEl, hasOlder }) {
  const { t } = useI18n()
  const v2t = useV2T()
  const settled = ref(false)
  const seeking = ref(false)
  let shown = false
  // The view goes to where the reader was before, then to the landing.
  async function settle() {
    shown = true
    await nextTick()
    await nextTick()
    settled.value = shown
  }
  onMounted(settle)
  onActivated(settle)
  onDeactivated(() => (shown = settled.value = false))

  watch(
    () => {
      const landing = settled.value && chat.landing
      const here = landing?.tab === tabKey.value && chat.historyPageByTab?.[landing.tab]
      return here?.initialized && (landing.said || landing.answered) ? landing : null
    },
    async (landing) => {
      if (!landing) return
      chat.landing = null
      const { tab, answered } = landing
      const said = answered || landing.said
      const rowOf = answered ? answeredRow : saidAt
      const find = () => rowOf(chat.messagesByTab[tab] || [], said, hasOlder.value)
      seeking.value = true
      const row = await openAt(find, reaches(said)).catch(() => null)
      seeking.value = false
      if (tabKey.value !== tab) return
      if (!row)
        return void ElMessage.info(
          answered ? v2t("room.answeredGone") : t("sessionViewer.find.notShown"),
        )
      if (answered && isOtherVersion(chat.messagesByTab[tab], row, answered))
        ElMessage.info(v2t("room.otherVersion"))
      const view = viewportEl.value
      const drawn = view?.querySelector(`[data-message-key="${CSS.escape(String(row.id))}"]`)
      const callId = said.tool ? callOf(row, said).call?.id : ""
      const place = drawn && placeInRow(drawn, { ...said, callId })
      // Calls in a row stand together where the first of them is.
      const other = !place && callId && view && placeInRow(view, { ...said, callId })
      if (place || other) showPlace(view, place || other)
    },
    { flush: "post", immediate: true },
  )
  return seeking
}
