/**
 * Where the reader of a room stands: it opens at the first message that is new,
 * and counts as read once its end is on the screen.
 */

import { computed, onBeforeUnmount, ref, watch } from "vue"

import { messageId } from "@/features/room/model/rows"
import { useRoomsStore } from "@/features/room/store/rooms"

/** `ref` of whether the page can be seen. */
function usePageSeen() {
  const seen = ref(!document.hidden)
  const look = () => (seen.value = !document.hidden)
  document.addEventListener("visibilitychange", look)
  onBeforeUnmount(() => document.removeEventListener("visibilitychange", look))
  return seen
}

/**
 * `tabKey`, `channel` and `rows` are refs of the open conversation, `session` a getter of its
 * session, `viewport` a getter of the column's viewport, `taken` whether another
 * message was asked for. Returns `firstUnread`, the id over which the line stands.
 */
export function useRoomReading({ chat, tabKey, channel, rows, session, viewport, taken }) {
  const rooms = useRoomsStore()
  const seen = usePageSeen()
  const firstUnread = ref("")
  // The tab whose first new message has been looked for.
  const settled = ref("")

  /** Whether the row stands above the view, or is not drawn. */
  function isAbove(row) {
    const view = viewport()?.viewportEl?.value
    const drawn = view?.querySelector(`[data-message-id="${CSS.escape(String(row?.id))}"]`)
    if (!row || !drawn) return true
    return drawn.getBoundingClientRect().top < view.getBoundingClientRect().top
  }

  watch(
    [tabKey, () => !!chat.historyPageByTab?.[tabKey.value]?.initialized],
    async ([tab, ready], before) => {
      if (tab !== before?.[0]) {
        settled.value = ""
        firstUnread.value = chat.firstUnreadByTab?.[tab] || ""
        delete chat.firstUnreadByTab?.[tab]
      }
      if (!ready || !channel.value || settled.value === tab) return
      const room = channel.value
      if (!rooms.loaded) await rooms.load()
      if (tabKey.value !== tab) return
      firstUnread.value ||= rooms.stateOf(session(), room)?.first_new || ""
      const id = firstUnread.value
      const row = () => rows.value.find((one) => messageId(one) === id)
      if (id && !taken() && viewport()?.isNearBottom?.value && isAbove(row()))
        await viewport().openAt(row)
      if (tabKey.value === tab) settled.value = tab
    },
    { immediate: true, flush: "post" },
  )

  const last = computed(() => messageId(rows.value.at(-1)))
  const atEnd = computed(
    () => seen.value && settled.value === tabKey.value && !!viewport()?.isNearBottom?.value,
  )
  watch(
    [atEnd, last, () => rooms.stateOf(session(), channel.value)?.new || 0],
    ([reads, id, news], [readBefore, idBefore] = []) => {
      if (!channel.value || !reads || !id) return
      if (news || !readBefore || id !== idBefore) void rooms.read(session(), channel.value, id)
    },
  )

  return { firstUnread }
}
