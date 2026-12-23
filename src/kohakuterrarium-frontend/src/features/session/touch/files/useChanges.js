/**
 * What differs from the last commit in a session's folders, asked through a
 * creature that works there. The pages of one session share what was loaded:
 * `at(creature, root)` is `{ data, loading, error }` and `load` asks anew.
 */

import { reactive } from "vue"

import { terrariumAPI } from "@/platform/api/api"

const shared = new WeakMap()

const keyOf = (session, creature, root) => [session, creature, root || ""].join("\u0000")

export function useChanges(ctx) {
  if (!shared.has(ctx)) shared.set(ctx, reactive({ entries: {}, asked: 0 }))
  const state = shared.get(ctx)
  const none = { data: null, loading: false, error: "" }

  const at = (creature, root) => state.entries[keyOf(ctx.sessionId.value, creature, root)] || none

  async function load(creature, root = "") {
    const session = ctx.sessionId.value
    const key = keyOf(session, creature, root)
    const asked = (state.asked += 1)
    state.entries[key] = { data: at(creature, root).data, loading: true, error: "", asked }
    let answer
    try {
      answer = { data: await terrariumAPI.getChanges(session, creature, { root }), error: "" }
    } catch (err) {
      const error = err?.response?.data?.detail || err?.message || String(err)
      answer = { data: null, error }
    }
    if (state.entries[key].asked === asked)
      state.entries[key] = { ...answer, loading: false, asked }
    return answer.data
  }

  return { at, load }
}
