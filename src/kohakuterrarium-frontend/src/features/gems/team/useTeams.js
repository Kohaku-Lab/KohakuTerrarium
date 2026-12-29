/** The teams of the Gems of the page, for the conversation and the panel. */

import { computed } from "vue"

import { teamsNow, teamsOf } from "@/features/gems/team/teams"
import { useConversationsStore } from "@/state/sessions/conversations"

/** `gem()` is its row; a team that ends while the page is open stays there as done. */
export function useTeams(gem) {
  const conversations = useConversationsStore()
  const opened = Date.now()
  return computed(() => {
    const { name, session_id: session, creature_id: creature } = gem() || {}
    return name ? teamsNow(teamsOf(conversations.rows, { name, session, creature }), opened) : []
  })
}
