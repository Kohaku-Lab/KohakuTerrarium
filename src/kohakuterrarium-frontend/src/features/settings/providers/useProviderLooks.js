import { reactive } from "vue"

import { settingsAPI } from "@/platform/api/api"

/** What a look at each provider found: `{busy}`, then `{ok, title, cause, detail, base_url}`. */
export function useProviderLooks() {
  const looks = reactive({})
  const newest = {}

  /** Look at a provider; the found address, when it was corrected. */
  async function look(name) {
    const turn = (newest[name] = (newest[name] || 0) + 1)
    looks[name] = { busy: true }
    const found = await settingsAPI.lookAtBackend(name).catch(() => null)
    if (turn !== newest[name]) return
    if (found) looks[name] = found
    else delete looks[name]
    return found
  }

  return { looks, look }
}
