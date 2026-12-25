import { onBeforeUnmount, onMounted, watch } from "vue"

import { attentionOverview, subscribeAttention } from "@/features/attention/store/attention"
import { useAttentionPrefs } from "@/features/attention/store/attentionPrefs"
import { useWaiting } from "@/features/shell/waiting/useWaiting"

const BASE_TITLE = "KohakuTerrarium"

/** `(!3 ●2)`: three things wait, somebody stands still for one of them (`?3`: nobody does), and two turns ended unseen. */
export function attentionDocumentTitle({ waiting = 0, held = false, finished = 0 }) {
  const marks = [waiting && `${held ? "!" : "?"}${waiting}`, finished && `●${finished}`]
  const shown = marks.filter(Boolean).join(" ")
  return shown ? `(${shown}) ${BASE_TITLE}` : BASE_TITLE
}

export function useDocumentAttention() {
  const prefs = useAttentionPrefs()
  const { count, held } = useWaiting()
  let unsubscribe

  function updateTitle() {
    if (typeof document === "undefined") return
    const title = prefs.state.dynamicTitle
      ? attentionDocumentTitle({
          waiting: count.value,
          held: held.value,
          finished: attentionOverview().finished,
        })
      : BASE_TITLE
    if (document.title !== title) document.title = title
  }

  onMounted(() => {
    unsubscribe = subscribeAttention(updateTitle)
    updateTitle()
  })
  onBeforeUnmount(() => unsubscribe?.())
  watch([() => prefs.state.dynamicTitle, count, held], updateTitle)
}
