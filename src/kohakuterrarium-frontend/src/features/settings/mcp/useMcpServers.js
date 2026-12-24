/** The MCP servers of one machine for Settings: the list, saving, and trying them. */

import { reactive, ref, watch } from "vue"

import { settingsAPI } from "@/platform/api/api"

/**
 * @param {import("vue").Ref<string>} node the machine whose servers are meant
 * @param {(error: unknown) => void} notLoaded told when the list cannot be read
 */
export function useMcpServers(node, notLoaded) {
  const servers = ref([])
  // By name: { busy } while it starts, then the answer of the test.
  const tries = reactive({})

  async function load() {
    const asked = node.value
    try {
      const { servers: found = [] } = (await settingsAPI.listMCP(asked)) || {}
      if (asked === node.value) servers.value = found
    } catch (error) {
      notLoaded(error)
    }
  }

  /** Start a server once and keep how that went beside it. */
  async function tryServer(name) {
    const asked = node.value
    const row = servers.value.find((one) => one.name === name)
    const mine = (tries[name] = reactive({ busy: true }))
    let result
    try {
      result = await settingsAPI.testMCP(name, row?.probe_timeout, { node: asked })
    } catch (error) {
      result = { ok: false, error: error?.response?.data?.detail || error.message }
    }
    if (tries[name] === mine) tries[name] = result
  }

  /** Save servers one after another, then start each once. */
  async function add(added) {
    for (const server of added) await settingsAPI.addMCP(server, node.value)
    await load()
    for (const { name } of added) tryServer(name)
  }

  async function remove(name) {
    await settingsAPI.removeMCP(name, node.value)
    delete tries[name]
    await load()
  }

  watch(node, () => {
    servers.value = []
    for (const name of Object.keys(tries)) delete tries[name]
    load()
  })

  return { servers, tries, load, add, remove, tryServer }
}
