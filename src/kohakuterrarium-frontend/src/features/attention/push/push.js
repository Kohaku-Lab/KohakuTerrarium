/**
 * Notifications of this browser, or of the app of a phone, while KT is closed. It has an
 * address, of a push service or of the app (`way.js`), and the server sends there what
 * waits for the user. It is renewed whenever a page starts, for a login, a language or a key that changed since.
 */

import { reactive } from "vue"

import { useAttentionPrefs } from "@/state/attention/attentionPrefs"
import { pushAPI } from "@/features/attention/push/api"
import { keepPush, keptPush } from "@/features/attention/push/kept"
import { pushWay } from "@/features/attention/push/way"
import { hasDesktopHost } from "@/platform/desktop/hostBridge"
import { appHands, inPhoneApp } from "@/platform/device/phoneApp"
import { inEditor } from "@/platform/desktop/vscode/editor"
import { useHostsStore } from "@/platform/hosts/hosts"
import { translate } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"
import { loadLaterTexts } from "@/platform/i18n/locales"
import { apiErrorDetail } from "@/platform/api/apiErrors"
import { hostHeaders } from "@/platform/api/hostHeaders"
import { sayHere } from "@/platform/ws/serverChanges/feed"

/** `failed` is why it could not be switched on, `service` when the push service was not reached. */
export const push = reactive({
  on: false,
  ended: true,
  told: true,
  given: true,
  works: true,
  busy: false,
  failed: "",
  devices: [],
})

/**
 * Why this page cannot have them, "" when it can: `desktop` (the app shows its own),
 * `app` (that of a phone, from before it had them), `otherHost`, `insecure`, `homescreen`, `unsupported` or `denied`.
 */
export function whyNoPush() {
  if (hasDesktopHost() || inEditor()) return "desktop"
  if (inPhoneApp() && !appHands()) return "app"
  if (!useHostsStore().isSameOrigin) return "otherHost"
  if (appHands()) return pushWay().permission() === "denied" ? "denied" : ""
  if (!window.isSecureContext) return "insecure"
  // Safari on an iPhone or iPad has them only for a page of the home screen.
  if (navigator.standalone === false) return "homescreen"
  if (!navigator.serviceWorker || !window.PushManager || typeof Notification === "undefined")
    return "unsupported"
  return Notification.permission === "denied" ? "denied" : ""
}

const HOLDERS = {
  target: "{target}",
  summary: "{summary}",
  tool: "{tool}",
  n: "{n}",
  name: "{name}",
}
const WORDS = {
  waitingTitle: "attention.notify.waitingTitle",
  waitingBody: "attention.notify.waitingBody",
  waitingBodySummary: "attention.notify.waitingBodySummary",
  allowTool: "chat.widget.allowTool",
  cutOffBody: "node.cutOff.told",
  cutOffMany: "node.cutOff.toldMany",
  crashedBody: "node.crashed.told",
  crashedMany: "node.crashed.toldMany",
  endedBody: "node.ended.told",
  endedMany: "node.ended.toldMany",
  completedTitle: "attention.notify.completedTitle",
  completedBody: "attention.notify.completedBody",
  completedBodySummary: "attention.notify.completedBodySummary",
  stoppedTitle: "attention.push.stoppedTitle",
  stoppedBody: "attention.push.stoppedBody",
  toldBody: "attention.push.toldBody",
  toldMore: "attention.push.toldMore",
  givenSession: "give.got.session",
  givenPearl: "give.got.pearl",
  answered: "attention.push.answered",
  now: "raise.compare.now",
  worksBody: "attention.push.worksBody",
  testTitle: "attention.push.testTitle",
  testBody: "attention.push.testBody",
}

/** The texts of the notifications in the language of the page; the server fills in who and what. */
async function words() {
  await loadLaterTexts()
  const { locale } = useLocaleStore()
  return Object.fromEntries(
    Object.entries(WORDS).map(([word, key]) => [word, translate(locale, key, HOLDERS)]),
  )
}

function take({ devices }) {
  push.devices = devices
  const kept = keptPush()
  const mine = devices.find((one) => one.id === kept?.id)
  push.on = !!mine
  if (mine) keepPush({ ...kept, arrives: !mine.trouble })
}

/** The row of this browser at the server, `{id, name, since, trouble}`; null while it is off. */
export const thisDevice = () => push.devices.find((one) => one.id === keptPush()?.id) || null

/** Tell the server of this browser; `was` is its id until now. */
async function register(key, was = keptPush()?.id || "") {
  const { state } = useAttentionPrefs()
  const { endpoint, keys } = await pushWay().subscribe(key)
  const { ended, told, given, works } = push
  const chosen = { ended, told, given, works }
  const wants = { waiting: state.notifyWaiting, ...chosen, preview: state.notificationPreview }
  const own = pushWay().wants(push)
  const body = { key, words: await words(), ...wants, works: false, ...own }
  const device = await pushAPI.put({ endpoint, keys, ...body, was })
  keepPush({ id: device.id, ...chosen, arrives: !device.trouble })
  await keepForWorker({ ...body, was: device.id })
}

/** Leave what renews a subscription that changes while KT is closed. */
async function keepForWorker(body) {
  const headers = { "Content-Type": "application/json", ...hostHeaders(useHostsStore().loginHost) }
  await pushWay().keep(body && { headers, body })
}

/** The id this browser got while KT was closed, or the one the page knows. */
const newestId = async (kept) => (await pushWay().renewedAs()) || kept.id

/** Show what this browser remembers, until the server has said what it knows. */
function takeWishes() {
  const kept = keptPush()
  push.on = !!kept
  for (const what of ["ended", "told", "given", "works"]) push[what] = kept?.[what] ?? push[what]
}

/** What the server knows of the devices of this account. */
export async function readPush() {
  takeWishes()
  take(await pushAPI.read())
}

/** One change after the other: each reads and writes the subscription. */
let last = Promise.resolve()
function inTurn(work) {
  last = last.then(work, work)
  return last
}

async function working(work) {
  push.busy = true
  push.failed = ""
  try {
    await inTurn(work)
  } catch (error) {
    // What a browser says when it does not reach its push service.
    push.failed = error?.name === "AbortError" ? "service" : apiErrorDetail(error, error?.message)
  } finally {
    push.busy = false
    await readPush().catch(() => {})
    sayHere()
  }
}

/** Switch it on; `allow()` asks the user for the permission of the browser. */
export async function switchPushOn(allow) {
  await allow()
  if (pushWay().permission() !== "granted") return
  // A new wish, also after it was switched off from elsewhere.
  await working(async () => register((await pushAPI.read()).key, ""))
}

async function leave() {
  const kept = keptPush()
  const id = kept && (await newestId(kept))
  keepPush(null)
  await keepForWorker(null)
  await pushWay().unsubscribe()
  if (id) await pushAPI.remove(id)
}

export const switchPushOff = () => working(leave)

/** Whether it tells of `what`: `ended` for a turn the user asked for, `told` for a result of a Gems, `given` for a copy that somebody gave, `works` for a turn that goes on. */
export async function choose(what, on) {
  push[what] = on
  await working(async () => register((await pushAPI.read()).key))
}

/** Switch another device of the account off. */
export const removeDevice = (id) => working(() => pushAPI.remove(id))

/** Send this browser a notification now; the reason when that failed. */
export async function tryPush() {
  const { trouble } = await pushAPI.tryIt(keptPush().id)
  await readPush()
  return trouble
}

/** Tell the server how it is with this browser now, if it was switched on here. */
export function renewPush() {
  if (whyNoPush()) return Promise.resolve()
  return inTurn(async () => {
    const kept = keptPush()
    // This login has none; the one before may have left something.
    if (!kept) return keepForWorker(null)
    takeWishes()
    const known = await pushAPI.read()
    // Switched off from another device.
    if ([kept.id, await newestId(kept)].some((id) => known.off.includes(id))) {
      keepPush(null)
      await keepForWorker(null)
    } else if (pushWay().permission() === "granted") await register(known.key)
    take(await pushAPI.read())
    sayHere()
  })
}
