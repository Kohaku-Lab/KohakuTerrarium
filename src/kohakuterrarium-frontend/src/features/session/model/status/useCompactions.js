/**
 * Every context compaction of a session, newest first, from its saved
 * events: {key, creature, ts, round, messages, status, summary}, `status`
 * being "done" or "skipped" (then `summary` is the reason), and who wrote it.
 *
 * `load()` reads each creature's events; it is asked again when the session
 * or its creatures change and when a compaction ends while `shown`.
 */

import { computed, ref, watch } from "vue"

import { whyOf, writerOf } from "@/features/chat/message/compaction"
import { savedSessionName } from "@/features/session/model/savedSession"
import { sessionAPI } from "@/platform/api/api"

const ENDED = { compact_complete: "done", compact_skipped: "skipped" }
const PAGE = 1000

async function eventsOf(session, agent) {
  const out = []
  let cursor = null
  do {
    const page = await sessionAPI.getEvents(session, {
      agent,
      types: Object.keys(ENDED),
      limit: PAGE,
      cursor,
    })
    out.push(...(page?.events || []))
    cursor = page?.next_cursor ?? null
  } while (cursor !== null)
  return out
}

export function compactionRows(creature, events) {
  return events.map((event) => ({
    key: `${creature}:${event.event_id}`,
    creature,
    ts: Number(event.ts) * 1000 || 0,
    round: event.round || 0,
    messages: event.messages_compacted || 0,
    status: ENDED[event.type],
    summary: event.summary || event.reason || "",
    ...writerOf(event),
    ...whyOf(event),
  }))
}

export function useCompactions(ctx, shown) {
  const rows = ref([])
  const error = ref("")
  const loading = ref(false)
  let turn = 0

  const names = computed(() => (ctx.instance.value?.creatures || []).map((c) => c.name))
  const ended = computed(
    () =>
      Object.values(ctx.chat.messagesByTab || {})
        .flat()
        .filter((m) => m?.role === "compact" && m.status !== "running").length,
  )

  async function load() {
    const session = savedSessionName(ctx)
    if (!session) return
    const mine = ++turn
    loading.value = true
    const read = await Promise.allSettled(
      names.value.map(async (name) => compactionRows(name, await eventsOf(session, name))),
    )
    if (mine !== turn) return
    loading.value = false
    const failed = read.filter((r) => r.status === "rejected").map((r) => r.reason)
    // A creature that has said nothing yet is not in the saved session.
    const real = failed.find((err) => err?.response?.status !== 404)
    error.value = real ? real.response?.data?.detail || real.message || String(real) : ""
    rows.value = read
      .flatMap((r) => (r.status === "fulfilled" ? r.value : []))
      .sort((a, b) => b.ts - a.ts)
  }

  watch(
    () =>
      shown.value ? [savedSessionName(ctx), names.value.join("\n"), ended.value].join("\0") : "",
    (key) => key && load(),
    { immediate: true },
  )
  return { rows, error, loading, load }
}
