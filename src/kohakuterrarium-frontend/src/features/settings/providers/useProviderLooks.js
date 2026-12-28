import { reactive } from "vue"

import { settingsAPI } from "@/platform/api/api"

/** What a look at each provider found: `{busy}`, then `{ok, title, cause, detail, base_url}`. */
export function useProviderLooks() {
  const looks = reactive({})
  const newest = {}

  /** Look at a provider, with the key `keyId` as `name/keyId`; the found address, when it was corrected. */
  async function look(name, keyId = "") {
    const at = keyId ? `${name}/${keyId}` : name
    const turn = (newest[at] = (newest[at] || 0) + 1)
    looks[at] = { busy: true }
    const found = await settingsAPI.lookAtBackend(name, "", keyId).catch(() => null)
    if (turn !== newest[at]) return
    if (found) looks[at] = found
    else delete looks[at]
    return found
  }

  return { looks, look }
}
