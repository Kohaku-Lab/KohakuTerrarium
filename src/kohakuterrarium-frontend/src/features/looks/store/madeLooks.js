/**
 * The looks this account has made, as the server of the page keeps them. They have the
 * shape of KT's own ones, but a picture is asked for only when it is first drawn, and
 * until it has come its address is empty.
 */

import { shallowReactive, shallowRef } from "vue"

import { looksAPI } from "@/features/looks/own/api"
import { useHostsStore } from "@/platform/hosts/hosts"
import { tablesAge } from "@/platform/ws/serverChanges/tables"

// A picture that did not come, or a look that is not in the list, is asked for again after this.
const AGAIN_MS = 10000

/** A look of the server as the page draws one; `forget()` gives its pictures back. */
export function drawnFrom(look) {
  const urls = shallowReactive({})
  const asked = new Set()
  let gone = false
  async function ask(name) {
    if (asked.has(name) || gone) return
    asked.add(name)
    try {
      const url = URL.createObjectURL(await looksAPI.picture(look, name))
      if (gone) URL.revokeObjectURL(url)
      else urls[name] = url
    } catch {
      setTimeout(() => asked.delete(name), AGAIN_MS)
    }
  }
  const files = {}
  for (const name of look.pictures)
    Object.defineProperty(files, name, {
      enumerable: true,
      get: () => (ask(name), urls[name] || ""),
    })
  const forget = () => {
    gone = true
    for (const url of Object.values(urls)) URL.revokeObjectURL(url)
  }
  return { ...look, given: false, files, forget }
}

const shelf = shallowRef({ host: undefined, looks: new Map(), limits: null, loaded: false })
// The age of the server's tables when the list was asked for.
let askedAge = -1
let coming = null
let askedAt = -Infinity

const hostNow = () => useHostsStore().activeHostId

/** Asks the server for the list; a look that is the same as before stays the same object. */
export function loadMade() {
  const host = hostNow()
  if (coming?.host === host) return coming.done
  askedAt = performance.now()
  askedAge = tablesAge.value
  const run = async () => {
    const before = shelf.value.host === host ? shelf.value : { looks: new Map(), limits: null }
    let answer = null
    try {
      answer = await looksAPI.list()
    } catch {
      // An older server has none, and the page shows the plain signs.
    }
    if (hostNow() !== host) return
    const looks = new Map()
    for (const look of answer?.looks || []) {
      const known = before.looks.get(look.id)
      looks.set(look.id, known?.version === look.version ? known : drawnFrom(look))
    }
    const kept = answer ? looks : before.looks
    for (const [id, look] of shelf.value.looks) if (kept.get(id) !== look) look.forget()
    shelf.value = { host, looks: kept, limits: answer?.limits || before.limits, loaded: true }
  }
  const done = run().finally(() => coming?.done === done && (coming = null))
  coming = { host, done }
  return done
}

/** The list of the present server; reactive. */
function here() {
  const now = shelf.value
  const known = now.host === hostNow() && now.loaded
  if (!known || askedAge !== tablesAge.value) loadMade()
  return known ? now : null
}

/** A look by its id, null while it is not known; reactive. */
export function madeLook(id) {
  const now = here()
  const look = now?.looks.get(id) || null
  // Made on another page meanwhile.
  if (now && !look && performance.now() - askedAt > AGAIN_MS) loadMade()
  return look
}

/** Whether the list is here; reactive. */
export const madeReady = () => !!here()
/** All of them, the oldest first; reactive. */
export const madeLooks = () => [...(here()?.looks.values() || [])]
/** How large the files of a new one may be, null where the server makes none; reactive. */
export const madeLimits = () => here()?.limits || null
