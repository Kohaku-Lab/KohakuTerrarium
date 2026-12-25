/** Keeps the counts of new messages of a session's channels at what the server says. */

import { onBeforeUnmount, watch } from "vue"

import { useRoomsStore } from "@/features/room/store/rooms"

export function useRoomCounts({ chat, sessionId }) {
  const rooms = useRoomsStore()
  onBeforeUnmount(rooms.watch())
  watch(
    [() => rooms.sessions[sessionId.value], () => (chat.visibleTabs || []).join("\n")],
    ([states]) => {
      for (const [name, state] of Object.entries(states || {})) {
        const tab = `ch:${name}`
        if (chat.visibleTabs?.includes(tab) || !state.new) {
          delete chat.unreadCounts[tab]
          delete chat.firstUnreadByTab[tab]
          continue
        }
        chat.unreadCounts[tab] = state.new
        chat.firstUnreadByTab[tab] = state.first_new
      }
    },
    { immediate: true },
  )
}
