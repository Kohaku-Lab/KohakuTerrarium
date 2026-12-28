/**
 * What differs from the last commit in a session's folders, asked through a
 * creature that works there. The pages of one session share what was loaded:
 * `at(creature, root)` is `{ data, loading, error, repo }` and `load` asks anew.
 * `repo` is the folder of the repository, null without one and undefined until it
 * is known; it stays while the machine does not answer.
 */

import { markRaw, reactive } from "vue"

import { terrariumAPI } from "@/platform/api/api"

const shared = new WeakMap()

const keyOf = (session, creature, root) => [session, creature, root || ""].join("\u0000")

export function useChanges(ctx) {
  if (!shared.has(ctx))
    shared.set(ctx, reactive({ entries: {}, asked: 0, now: markRaw(new Map()) }))
  const state = shared.get(ctx)
  const none = { data: null, loading: false, error: "" }

  const at = (creature, root) => state.entries[keyOf(ctx.sessionId.value, creature, root)] || none

  /** Whoever asks for the same in one moment shares the answer. */
  function load(creature, root = "") {
    const key = keyOf(ctx.sessionId.value, creature, root)
    if (!state.now.has(key)) {
      state.now.set(key, ask(creature, root, key))
      queueMicrotask(() => state.now.delete(key))
    }
    return state.now.get(key)
  }

  async function ask(creature, root, key) {
    const session = ctx.sessionId.value
    const asked = (state.asked += 1)
    const { data: before, repo } = at(creature, root)
    state.entries[key] = { data: before, repo, loading: true, error: "", asked }
    let answer
    try {
      const data = await terrariumAPI.getChanges(session, creature, { root })
      answer = { data, error: "", repo: (data?.reason !== "no_git" && data?.root) || null }
    } catch (err) {
      const error = err?.response?.data?.detail || err?.message || String(err)
      answer = { data: null, error, repo }
    }
    if (state.entries[key].asked === asked)
      state.entries[key] = { ...answer, loading: false, asked }
    return answer.data
  }

  return { at, load }
}
