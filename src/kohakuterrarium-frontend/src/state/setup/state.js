/**
 * Where setup stands, for the parts of the page that look different until it
 * is finished. `setup.view` is what the server said last; null before that.
 */

import { reactive, ref } from "vue"

import { useLocaleStore } from "@/platform/i18n/locale"
import { useTabsStore } from "@/state/tabs/tabs"
import { currentPages, returnToPages } from "@/platform/navigation/touchHistory"
import { activeSection, openSettingsSection } from "@/state/settings/settingsNav"
import { accountKey } from "@/platform/hosts/accountKey"
import { setupAPI } from "@/state/setup/setupApi"
import { readLocalPref, writeLocalPref } from "@/platform/prefs/uiPrefs"

const FINE = "kt.setup.fine"
const FOLLOWED = "kt.setup.session"
// A provider that the user named "demo" has other presets.
const DEMO = /^demo\/demo-(en|zh-TW|zh-CN|ja|ko|de)$/

export const setup = reactive({ view: null, failed: false })

/** The session with a bar over it: the practice session, or the first one until it has answered. */
export const followed = ref(readFollowed())

/** Whether somebody was led to the ways to connect a provider and has not left them. */
export const connecting = ref(false)

/** Whether the first steps stand in place of the lab although a model answers already. */
export const stepsOpen = ref(false)

/** What the start page says of a provider that was connected a moment ago. */
export const justConnected = ref("")

/** The provider whose row the ways are opened at, or "". */
export const wantedRow = ref("")

/** Whether the ways to connect a model offer to lead through one. */
export const showing = ref(false)

// Where the user was: `{ tab, pages, returns }`, with the pages of a phone behind that tab.
let before = null

function whereNow() {
  const { activeTab } = useTabsStore()
  if (activeTab?.kind === "settings") return { ...activeTab, section: activeSection.value }
  return activeTab && { ...activeTab }
}

/**
 * Open Settings at the list of what can be connected; `show` offers to lead through a way, and
 * `row` names the provider to show. Leaving it goes back to where the user was; the tab `from`
 * waits for the model and is shown again as soon as there is one, which calls `then`.
 */
export function connectModel({ show = false, row = "", from = null, then = null } = {}) {
  before = { tab: from || whereNow(), pages: currentPages(), returns: Boolean(from), then }
  showing.value = show
  wantedRow.value = row
  connecting.value = true
  openSettingsSection("providers", { anchor: row ? `provider:${row}` : "add-provider" })
}

let looked = false

/** On the first call since the page was loaded: open the ways again where an attempt was left in Settings. */
export async function cameBack() {
  if (looked) return
  looked = true
  if (!setup.view) await loadSetup()
  if (setup.view?.attempt && !unfinished(setup.view) && !connecting.value) connectModel()
}

/** Forget where the user was led from. */
export function leaveConnecting() {
  connecting.value = false
  before = null
}

/** Go back to where the user was; false when that is not known. */
export function backToBefore() {
  const { tab, pages } = before || {}
  if (!tab) return false
  leaveConnecting()
  returnToPages(pages, tab.id)
  useTabsStore().openTab(tab)
  return true
}

/** Go back to the tab that waits for a model; false when none does. */
export function backToAsker() {
  const { returns, then } = before || {}
  if (!returns || !backToBefore()) return false
  then?.()
  return true
}

/** Open another page from here with `open`; Back leads from it to where the user was. */
export async function onwards(open) {
  const { pages } = before || {}
  await open()
  returnToPages(pages, useTabsStore().activeId)
}

let asking = null

/** Ask the server; several callers at once share one request in one language. */
export function loadSetup() {
  const lang = useLocaleStore().locale
  if (asking?.lang === lang) return asking.done
  const mine = { lang }
  const newest = (act) => (value) => asking === mine && act(value)
  asking = mine
  mine.done = setupAPI
    .view()
    .then(newest(keepView))
    .catch(newest(() => (setup.failed = true)))
    .finally(newest(() => (asking = null)))
  return mine.done
}

/** Keep `view`; what a search found, and what KT installs, stay when `view` is from before that. */
export function keepView(view) {
  const { searched, found, other, installs, starter } = setup.view || {}
  if (view.audience === "owner") view = { installs, starter, ...view }
  if (searched && view.audience === "owner" && !view.searched)
    view = { ...view, searched, found, other }
  setup.view = view
  setup.failed = false
  writeLocalPref(accountKey(FINE), unfinished(view) ? null : "1")
}

/** Whether `view` has a first run that is not over. */
export const unfinished = (view) => Boolean(view && (view.needed || view.fresh))

/** In a first run, have the creatures that come with KT put in place; whether there may be some now. */
export async function bringCreatures() {
  if (!setup.view) await loadSetup()
  if (!unfinished(setup.view) || setup.view.audience !== "owner") return false
  if (!setup.view.searched) keepView(await setupAPI.detect())
  return true
}

/** Whether setup was over when this browser last asked. */
export const wasFine = () => readLocalPref(accountKey(FINE)) === "1"

export const isDemo = (instance) => DEMO.test(instance?.llm_name || "")

/** Follow session `id`, a `lesson` of the tutorial or the `first` one; null follows none. */
export function follow(id, kind = "lesson") {
  followed.value = id ? { id, kind } : null
  writeLocalPref(FOLLOWED, id ? `${kind}:${id}` : null)
}

/** The followed session stops and comes back under another id. */
export function followedReturns(returning) {
  if (followed.value) followed.value = { ...followed.value, returning }
}

function readFollowed() {
  const [kind, ...id] = (readLocalPref(FOLLOWED) || "").split(":")
  return id.length ? { kind, id: id.join(":") } : null
}
