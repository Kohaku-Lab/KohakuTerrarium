/** The servers that KT reaches with the user's SSH, and what is done with them. */

import { defineStore } from "pinia"
import { ref } from "vue"

import { sshAPI } from "@/features/settings/lab/ssh/api"
import { createChangePoller } from "@/platform/ws/serverChanges/poller"

const POLL_MS = 1500

export const useSshServersStore = defineStore("sshServers", () => {
  /** What the server says of each; null where it has none to tell, as in the app of a phone. */
  const servers = ref(null)
  const busy = ref(false)
  let asked = 0

  async function refresh() {
    const mine = ++asked
    const next = await sshAPI.read().catch(() => null)
    if (mine === asked && next) servers.value = next
    return next !== null
  }
  const poller = createChangePoller("ssh_servers", refresh, POLL_MS, { immediate: true })

  /** Does what `call` asks for, which answers with the servers. Throws what it throws. */
  async function act(call) {
    busy.value = true
    try {
      const said = await call()
      asked++
      servers.value = said.servers || said
      return said
    } finally {
      busy.value = false
    }
  }

  return {
    servers,
    busy,
    add: (values) => act(() => sshAPI.add(values)),
    again: (id) => act(() => sshAPI.again(id)),
    knowHost: (id, key) => act(() => sshAPI.knowHost(id, key)),
    remove: (id, there, anyway) => act(() => sshAPI.remove(id, there, anyway)),
    /** The server whose machine has the pairing `id`. */
    ofPairing: (id) => servers.value?.find((one) => one.pairing && one.pairing === id),
    start: () => poller.start(),
    stop: () => poller.stop(),
  }
})
