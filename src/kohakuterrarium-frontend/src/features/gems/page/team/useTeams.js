/** The teams of the Gems of the page, for the conversation and the panel. */

import { computed } from "vue"

import { teamsNow, teamsOf } from "@/features/gems/page/team/teams"
import { useConversationsStore } from "@/state/sessions/conversations"

/** `gem()` is its row. `all` are its teams, `now` those worth a row; one that ends while the page is open stays as done. */
export function useTeams(gem) {
  const conversations = useConversationsStore()
  const opened = Date.now()
  const all = computed(() => {
    const { name, session_id: session, creature_id: creature } = gem() || {}
    return name ? teamsOf(conversations.rows, { name, session, creature }) : []
  })
  return { all, now: computed(() => teamsNow(all.value, opened)) }
}
