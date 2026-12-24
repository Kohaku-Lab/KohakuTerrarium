/** Whether the server of this page has stopped answering, and answers again. */

import { ref } from "vue"

import { useHostsStore } from "@/platform/hosts/hosts"
import { isReachable } from "@/platform/hosts/probe"

/** A server that only lost one socket is back before this. */
export const FIRST_LOOK_MS = 1500
export const NEXT_LOOK_MS = 5000

export const serverSilent = ref(false)

let timer = null

/** A connection or the network was lost: look whether the server still answers, until it does. */
export function doubtServer() {
  timer ??= setTimeout(look, FIRST_LOOK_MS)
}

/** It answered, or nobody looks at the page. */
export function trustServer() {
  clearTimeout(timer)
  timer = null
  serverSilent.value = false
}

/** The device has a network again: look now instead of at the next time. */
export function lookAgain() {
  if (timer === null) return
  clearTimeout(timer)
  timer = setTimeout(look, 0)
}

async function look() {
  const mine = timer
  const answers = await isReachable(useHostsStore().activeHost?.url)
  if (mine !== timer) return
  if (answers) return trustServer()
  serverSilent.value = true
  timer = setTimeout(look, NEXT_LOOK_MS)
}
