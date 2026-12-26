/** What commands of the session's creatures left running, such as a test server, and ending it. */

import { onBeforeUnmount, onMounted, ref } from "vue"

import { useSettled } from "@/features/session/model/changes/useSettled"
import { terrariumAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"

const EVERY_MS = 5000
// What one place has read, every place of the same session shows.
const read = new WeakMap()

function stateOf(ctx) {
  if (!read.has(ctx)) read.set(ctx, { rows: ref([]), error: ref(""), asked: 0 })
  return read.get(ctx)
}

/**
 * `rows` is the server's list, the oldest first: `{ id, node, tool, command, creature, here, open, since }`.
 * It is read after every turn and job, and with `often` every few seconds while the page is in sight.
 */
export function useLeftRunning(ctx, { often = true } = {}) {
  const state = stateOf(ctx)
  const { rows, error } = state
  let timer = 0

  async function look() {
    const mine = ++state.asked
    const id = ctx.sessionId.value
    if (!id) return
    try {
      const found = await terrariumAPI.listLeftRunning(id)
      if (mine === state.asked) rows.value = Array.isArray(found) ? found : []
    } catch {
      // The next look may find the server again; until then the last list stands.
    }
  }

  async function end(row) {
    error.value = ""
    try {
      await terrariumAPI.endLeftRunning(ctx.sessionId.value, row.id, row.node)
    } catch (err) {
      if (err?.response?.status !== 404) error.value = apiErrorDetail(err)
    }
    await look()
  }

  onMounted(() => {
    look()
    if (often) timer = setInterval(() => document.hidden || look(), EVERY_MS)
  })
  onBeforeUnmount(() => clearInterval(timer))
  useSettled(ctx.chat, look)
  return { rows, error, end }
}
