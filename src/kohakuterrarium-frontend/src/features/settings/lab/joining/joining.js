/** Whether other machines may join: the switch, and the command that brings one. */

import { defineStore } from "pinia"
import { computed, ref } from "vue"

import { labJoinAddress } from "@/features/cluster/joinAddress"
import { useClusterStore } from "@/state/machines/cluster"
import { joiningAPI } from "@/features/settings/lab/joining/api"
import { labAPI } from "@/platform/api/api"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { isLoopback } from "@/platform/hosts/address"
import { useAuthStore } from "@/platform/hosts/auth"
import { useHostsStore } from "@/platform/hosts/hosts"
import { pageOrigin } from "@/platform/hosts/pageOrigin"
import { createChangePoller } from "@/platform/ws/serverChanges/poller"

const POLL_MS = 4000

/** Whether the server would have the user type the admin token first. */
function asksForToken() {
  const auth = useAuthStore()
  return auth.adminTokenEnabled && !auth.isAdmin && !useHostsStore().activeAdminToken
}

export const useJoiningStore = defineStore("joining", () => {
  /** What the server says of its switch; null while it is not known. */
  const status = ref(null)
  const token = ref("")
  /** The id of the account a new machine is for; undefined for the user's own. */
  const account = ref()
  const busy = ref(false)
  /** What went wrong with the last change: `{ reason, message }`, or null. */
  const refused = ref(null)
  let asked = 0

  const isOn = computed(() => Boolean(status.value) && status.value.state !== "closed")

  /** Where other machines join, null while they cannot. */
  const address = computed(() => {
    const now = status.value
    if (!now?.address) return null
    // The start command says where to listen, not under which name others know this computer.
    const page = useHostsStore().activeHost?.url || pageOrigin()
    if (now.given && !isLoopback(new URL(page).hostname)) return labJoinAddress(page, now.address)
    return now.address
  })
  const port = computed(
    () => /:(\d+)(?:\/|$)/.exec(status.value?.address || "")?.[1] || status.value?.port,
  )

  async function readToken() {
    const found = await joiningAPI.token(account.value).catch(() => "")
    token.value = isOn.value ? found : ""
  }

  async function take(next) {
    status.value = next
    if (!isOn.value) token.value = ""
    // At hand before the button is pressed: a browser copies only right after a click.
    else if (!token.value && !asksForToken()) await readToken()
  }

  async function refresh() {
    const mine = ++asked
    try {
      const next = await joiningAPI.read()
      if (mine === asked) await take(next)
      return true
    } catch {
      return false
    }
  }

  const poller = createChangePoller("joining", refresh, POLL_MS, { immediate: true })

  async function act(call) {
    busy.value = true
    refused.value = null
    try {
      await call()
      return true
    } catch (error) {
      refused.value = {
        reason: error?.response?.data?.detail?.error,
        message: apiErrorDetail(error),
      }
      return false
    } finally {
      busy.value = false
    }
  }

  /** Change some values of the switch; it holds at once. Resolves to whether it did. */
  const change = (values) =>
    act(async () => {
      asked++
      const next = await joiningAPI.change(values)
      asked++
      // The code and the machines may be long in coming: the switch is free without them.
      void take(next)
      void useClusterStore().hydrate()
    })

  /** Have the pass code for `command`, also where the admin token is asked for first. */
  const prepare = async () => void (token.value || (await readToken()))

  /** Have the command be for machines of another account. */
  async function belongTo(id) {
    account.value = id
    token.value = ""
    await readToken()
  }

  /** Make a new pass code; the old one lets nobody in any more. */
  const renew = () =>
    act(async () => (token.value = (await labAPI.rotatePairingToken(account.value)).token))

  /** The same for the machines of `id`, whichever account the command here is for. */
  const renewFor = (id) =>
    act(async () => {
      await labAPI.rotatePairingToken(id)
      token.value = ""
      if (isOn.value) await readToken()
    })

  /** The line for the terminal of the other machine; `name` is that computer's own if empty. */
  function command({ name = "", atLogin = false } = {}) {
    if (!address.value || !token.value) return ""
    const called = name ? `--name ${name} ` : ""
    // zsh would look for files with the brackets of an IPv6 address.
    const at = address.value.includes("[") ? `"${address.value}"` : address.value
    // What starts at login is known by its name from then on.
    if (atLogin)
      return `kt service install --client ${called || "--name worker-1 "}--host-url ${at} --host-token=${token.value}`
    return `kt client ${called}--host ${at} --token=${token.value}`
  }

  return {
    status,
    token,
    account,
    busy,
    refused,
    isOn,
    address,
    port,
    refresh,
    change,
    belongTo,
    renew,
    renewFor,
    prepare,
    command,
    start: () => poller.start(),
    stop: () => poller.stop(),
  }
})
