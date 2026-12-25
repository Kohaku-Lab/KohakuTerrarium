/** The memory of creatures as last read from the server, by session and creature. */

import { defineStore } from "pinia"
import { ref } from "vue"

import { memoryAPI } from "@/features/memory/store/memoryApi"

const keyOf = (session, creature) => `${session}:${creature}`

export const useMemoryStore = defineStore("memory", () => {
  // key -> {notes, gone, kept, team, loading, error}: the answer of the server as it is
  const entries = ref({})
  const requests = new Map()

  function patch(key, change) {
    const old = entries.value[key] || { notes: [], loading: false, error: "" }
    entries.value = { ...entries.value, [key]: { ...old, ...change } }
  }

  function getFor(session, creature) {
    return entries.value[keyOf(session, creature)] || null
  }

  function forget(session, creature) {
    const key = keyOf(session, creature)
    requests.set(key, (requests.get(key) || 0) + 1)
    const { [key]: _, ...rest } = entries.value
    entries.value = rest
  }

  /** Read the notes; an answer overtaken by a later request is dropped. */
  async function load(session, creature) {
    if (!session || !creature) return
    const key = keyOf(session, creature)
    const request = (requests.get(key) || 0) + 1
    requests.set(key, request)
    patch(key, { loading: true })
    let change
    try {
      const { notes, gone, kept, team } = await memoryAPI.read(session, creature)
      change = { notes, gone, kept, team, error: "" }
    } catch (err) {
      change = { error: err?.response?.data?.detail || err?.message || String(err) }
    }
    if (requests.get(key) === request) patch(key, { ...change, loading: false })
  }

  /** Save or delete one note; returns the newer note that stopped it as `conflict`, and what is `stale` now. */
  async function write(session, creature, note) {
    const key = keyOf(session, creature)
    const answer = await memoryAPI.write(session, creature, note)
    take(key, answer)
    return { conflict: answer.conflict, stale: answer.stale || [] }
  }

  /** Give the project the kept notes it had while its folder was `folder`. */
  async function takeOver(session, creature, folder) {
    take(keyOf(session, creature), await memoryAPI.takeOver(session, creature, folder))
  }

  function take(key, { notes, gone, kept, team }) {
    requests.set(key, (requests.get(key) || 0) + 1)
    patch(key, { notes, gone, kept, team, loading: false, error: "" })
  }

  return { entries, getFor, forget, load, write, takeOver }
})
