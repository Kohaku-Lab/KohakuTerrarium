/** Whether the server of this page has stopped answering, and answers again. */

import { getActivePinia } from "pinia"
import { ref } from "vue"

import { useHostsStore } from "@/platform/hosts/hosts"
import { sayHello } from "@/platform/hosts/probe"
import { inEditor } from "@/platform/desktop/vscode/editor"

/** A server that only lost one socket is back before this. */
export const FIRST_LOOK_MS = 1500
/** From the beginning of one look to that of the next. */
export const NEXT_LOOK_MS = 5000
const ANSWER_MS = 5000

export const serverSilent = ref(false)
/** It answers, but was started again and lets this page in no more: nothing reaches it, as when it is silent. */
export const pageShutOut = ref(false)
/** Goes up when the way to the server may be another one than before: each open socket shows that it still works. */
export const linkChecks = ref(0)

/** Goes up when a connection that is newer than others was answered: these should have been, too. */
export const newerAnswers = ref(0)
/** Goes up when a connection is dead although the server answers: what was sent before may hang. */
export const deadWays = ref(0)

let timer = null
let heardAt = 0

export const checkLinks = () => void (linkChecks.value += 1)

/** Something of the server arrived. */
export const heardServer = () => void (heardAt = Date.now())
export const saidSince = (time) => heardAt > time
/** The first word on a connection that was opened just now. */
export const newerAnswered = () => void (newerAnswers.value += 1)
export const wayDied = () => void (deadWays.value += 1)

/** A connection or the network was lost: look whether the server still answers, until it does. */
export function doubtServer({ now = false } = {}) {
  // A page that is still being loaded has nobody to tell yet.
  if (document.visibilityState === "hidden" || !getActivePinia()) return
  if (now && !serverSilent.value) lookAgain()
  timer ??= setTimeout(look, now ? 0 : FIRST_LOOK_MS)
}

/** Nobody looks at the page: ask no more. */
export function restServer() {
  clearTimeout(timer)
  timer = null
  serverSilent.value = pageShutOut.value = false
}

/** It answered. */
export function trustServer() {
  const doubted = timer !== null
  restServer()
  if (doubted) checkLinks()
}

/** The device has a network again: look now instead of at the next time. */
export function lookAgain() {
  if (timer === null) return
  clearTimeout(timer)
  timer = setTimeout(look, 0)
}

async function look() {
  const mine = timer
  const begun = Date.now()
  const hosts = useHostsStore()
  const answer = await sayHello(hosts.activeHost?.url, ANSWER_MS)
  if (mine !== timer) return
  // A slow network may bring other things first.
  const shutOut = answer?.wants === "launch" && hosts.isSameOrigin && !inEditor()
  if (!shutOut && (answer || heardAt > begun)) return trustServer()
  pageShutOut.value = shutOut
  serverSilent.value = true
  timer = setTimeout(look, Math.max(0, begun + NEXT_LOOK_MS - Date.now()))
}
