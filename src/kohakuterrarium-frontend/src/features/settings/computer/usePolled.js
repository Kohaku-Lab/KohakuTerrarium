import { onBeforeUnmount, ref } from "vue"

import { apiErrorDetail } from "@/platform/api/apiErrors"

const POLL_MS = 2000

/** Settings of a node that change by themselves while `goesOn(value)`: then they are read again with `read`. */
export function usePolled(read, goesOn) {
  const value = ref(null)
  const error = ref("")
  const busy = ref(false)
  let timer = 0
  let asked = 0

  /** Show what `ask` answers, unless something newer was asked meanwhile. */
  async function take(ask = read) {
    const mine = ++asked
    clearTimeout(timer)
    try {
      const next = await ask()
      if (mine !== asked) return
      value.value = next
      error.value = ""
    } catch (err) {
      if (mine === asked) error.value = apiErrorDetail(err)
    }
    if (mine === asked && value.value && goesOn(value.value)) timer = setTimeout(take, POLL_MS)
  }

  /** The same for a change the user made: the controls wait for it. */
  async function run(ask) {
    busy.value = true
    try {
      await take(ask)
    } finally {
      busy.value = false
    }
  }

  onBeforeUnmount(() => {
    asked++
    clearTimeout(timer)
  })
  return { value, error, busy, take, run }
}
