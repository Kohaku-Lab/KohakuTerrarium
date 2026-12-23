/** Whether the server of this page has stopped answering, and answers again. */

import { ref } from "vue"

import { useHostsStore } from "@/platform/hosts/hosts"
import { isReachable } from "@/platform/hosts/probe"

/** A server that only lost one socket is back before this. */
export const FIRST_LOOK_MS = 1500
export const NEXT_LOOK_MS = 5000

export const serverSilent = ref(false)

let timer = null

/** A connection was lost: look whether the server still answers, until it does. */
export function doubtServer() {
  timer ??= setTimeout(look, FIRST_LOOK_MS)
}

/** It answered, or nobody looks at the page. */
export function trustServer() {
  clearTimeout(timer)
  timer = null
  serverSilent.value = false
}

async function look() {
  const mine = timer
  const answers = await isReachable(useHostsStore().activeHost?.url)
  if (mine !== timer) return
  if (answers) return trustServer()
  serverSilent.value = true
  timer = setTimeout(look, NEXT_LOOK_MS)
}
