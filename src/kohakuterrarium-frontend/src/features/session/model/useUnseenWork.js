/**
 * The chat store hears of a creature's work from the moment it connects. What
 * a creature was doing before that, and whose conversation is not loaded, is
 * asked for here once, so that marks and job lists count it.
 */

import { computed, watch } from "vue"

import { tabKeyFor } from "@/state/sessions/members/creatureKeys"
import { useConversationsStore } from "@/state/sessions/conversations"
import { terrariumAPI } from "@/platform/api/api"

/** Jobs as the server lists them, by id, as the chat store keeps them. */
export function jobsById(rows, now = Date.now()) {
  return Object.fromEntries(
    rows.map((row) => [
      row.job_id,
      {
        name: row.type_name,
        type: row.job_type === "subagent" ? "subagent" : "tool",
        startedAt: now - Math.round((row.duration || 0) * 1000),
        promotable: !row.background,
      },
    ]),
  )
}

/** Whether the server's row of a creature has it at work: in a turn, also one that waits for
 *  the user, or with a job that runs on without one. */
const atWork = ({ turn, is_processing: processing }) =>
  turn?.state === "running" || (turn?.state === "waiting" && !!processing)

export function useUnseenWork(ctx) {
  const { chat } = ctx
  const conversations = useConversationsStore()
  const asked = new Set()

  // A new connection may have missed the start of a turn.
  watch(
    () => chat.wsStatus,
    (status) => status !== "open" && asked.clear(),
  )

  // Creatures at work of whom the store has heard nothing.
  const unseen = computed(() => {
    if (chat.wsStatus !== "open") return []
    const row = conversations.liveRows.find((r) => r.runtime_id === ctx.instanceId.value)
    return (row?.creatures || [])
      .filter(atWork)
      .map((c) => ({ ...c, tab: tabKeyFor(c.name, chat._rootSourceName) }))
      .filter(({ tab }) => tab !== chat.activeTab && !(tab in chat.processingByTab))
  })

  async function ask(tabs) {
    tabs.forEach((tab) => asked.add(tab))
    // The rows may be from before the chat connected; a turn that ended by then sends no event.
    await conversations.fetchAll({ force: true })
    const working = unseen.value.filter(({ tab }) => tabs.includes(tab))
    await Promise.all(
      working.map(async ({ tab, creature_id: id, is_processing: works }) => {
        try {
          const rows = await terrariumAPI.listCreatureJobs(ctx.sessionId.value, id)
          chat.noteWork(tab, jobsById(rows), works)
        } catch {
          asked.delete(tab)
        }
      }),
    )
  }

  watch(
    unseen,
    (list) => {
      const tabs = list.map(({ tab }) => tab).filter((tab) => !asked.has(tab))
      if (tabs.length) ask(tabs)
    },
    { immediate: true },
  )
}
