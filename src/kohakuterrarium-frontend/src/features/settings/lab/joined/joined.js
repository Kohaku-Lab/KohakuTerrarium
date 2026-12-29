/** The other KohakuTerrariums this computer works for, and the one it asks now. */

import { computed, ref } from "vue"

import { joinedAPI } from "@/features/settings/lab/joined/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { useVisibilityInterval } from "@/platform/time/useVisibilityInterval"

const POLL_MS = 2000

/** What somebody pasted into the field for the address: the whole command brings the code along. */
export function readTyped(text) {
  const [address = "", code = ""] = text
    .trim()
    .replace(/^kt\s+join\s+/, "")
    .split(/\s+/)
  return { address, code }
}

export function useJoined() {
  /** What this computer says; null where it cannot join others, as in the app of a phone. */
  const status = ref(null)
  const busy = ref(false)
  /** What went wrong last: `{ reason, detail }`, where the server gave a reason. */
  const refused = ref(null)
  let asked = 0

  async function refresh() {
    const mine = ++asked
    const next = await joinedAPI.read().catch(() => null)
    if (mine === asked && next?.hosts) status.value = next
  }
  void refresh()
  useVisibilityInterval(refresh, POLL_MS)

  async function act(call) {
    busy.value = true
    refused.value = null
    asked++
    try {
      status.value = await call()
      return true
    } catch (error) {
      const said = error?.response?.data?.detail
      refused.value = said?.error
        ? { reason: said.error, detail: said.detail }
        : { reason: "", detail: apiErrorDetail(error) }
      return false
    } finally {
      asked++
      busy.value = false
    }
  }

  return {
    status,
    busy,
    problem: computed(() => refused.value || status.value?.failed || null),
    join: (address, code) => act(() => joinedAPI.join(address, code)),
    giveUp: () => act(joinedAPI.giveUp),
    move: (id, address) => act(() => joinedAPI.move(id, address)),
    again: (id) => act(() => joinedAPI.again(id)),
    atLogin: (id, on) => act(() => joinedAPI.atLogin(id, on)),
    leave: (id) => act(() => joinedAPI.leave(id)),
  }
}
