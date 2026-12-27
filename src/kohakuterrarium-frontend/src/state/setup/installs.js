/**
 * What the user asked KT to install and has not connected yet. It goes on in KT, whatever
 * page is open; here it is only shown, and asked for again while something is being done.
 */

import { computed, onScopeDispose } from "vue"

import { useAuditStore } from "@/state/audit/audit"
import { setupAPI } from "@/state/setup/setupApi"
import { setup } from "@/state/setup/state"

const LOOK_MS = 1000

let watchers = 0
let timer = 0
// Counts what was pressed: an answer asked for before that is out of date.
let pressed = 0

const rows = computed(() => setup.view?.installs || [])
const busy = computed(() => rows.value.some((row) => row.state === "installing"))

function take({ installs }) {
  const came = rows.value.filter((row) => row.state === "installing" && !isAtWork(row.id, installs))
  // The user asked for them, so they are no news on the audit page.
  if (came.length)
    void useAuditStore().accept(...came.map((row) => `packages.full_access/${row.package}`))
  if (setup.view) setup.view = { ...setup.view, installs }
  plan()
}

function plan() {
  clearTimeout(timer)
  if (watchers && busy.value) timer = setTimeout(look, LOOK_MS)
}

const isAtWork = (id, list) => list.some((row) => row.id === id && row.state === "installing")

async function look() {
  const before = pressed
  try {
    const found = await setupAPI.installs()
    if (before === pressed) take(found)
  } catch {
    // The phone may have put the page to sleep, or KT starts again.
    if (watchers) timer = setTimeout(look, 3 * LOOK_MS)
  }
}

async function press(work) {
  pressed++
  clearTimeout(timer)
  try {
    take(await work())
  } catch (error) {
    plan()
    throw error
  }
}

/** `rows` as the server tells them; the calls end with the rows as they are then. */
export function useInstalls() {
  watchers++
  plan()
  onScopeDispose(() => {
    watchers--
    if (!watchers) clearTimeout(timer)
  })
  return {
    rows,
    busy,
    look,
    begin: (id) => press(() => setupAPI.install(id)),
    stop: (id) => press(() => setupAPI.stopInstall(id)),
  }
}
