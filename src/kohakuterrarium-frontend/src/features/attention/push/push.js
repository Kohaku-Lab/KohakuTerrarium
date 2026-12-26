/**
 * Notifications of this browser while KT is closed. The browser gives an address at the
 * push service of its maker, and the server sends there what waits for the user. It is
 * renewed whenever a page starts, for a login, a language or a key that changed since.
 */

import { reactive } from "vue"

import { useAttentionPrefs } from "@/state/attention/attentionPrefs"
import { pushAPI } from "@/features/attention/push/api"
import { keepPush, keptPush } from "@/features/attention/push/kept"
import { readyNotices } from "@/features/attention/store/noticeWorker"
import { hasDesktopHost } from "@/platform/desktop/hostBridge"
import { inPhoneApp } from "@/platform/device/phoneApp"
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
  busy: false,
  failed: "",
  devices: [],
})

/**
 * Why this page cannot have them, "" when it can: `desktop` (the app shows its own),
 * `app` (that of a phone), `otherHost`, `insecure`, `homescreen`, `unsupported` or `denied`.
 */
export function whyNoPush() {
  if (hasDesktopHost() || inEditor()) return "desktop"
  if (inPhoneApp()) return "app"
  if (!useHostsStore().isSameOrigin) return "otherHost"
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
/** Where `public/notices-sw.js` finds it. */
const RENEWAL = "/kt-push-renewal"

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

const bytesOf = (key) =>
  Uint8Array.from(atob(key.replaceAll("-", "+").replaceAll("_", "/")), (c) => c.charCodeAt(0))

const sameKey = (subscription, key) => {
  const held = subscription.options?.applicationServerKey
  return !held || String(new Uint8Array(held)) === String(bytesOf(key))
}

/** The subscription of this browser for `key`, made anew when it has none or one for another key. */
async function subscribed(key) {
  const worker = await readyNotices()
  const held = await worker.pushManager.getSubscription()
  if (held && sameKey(held, key)) return held
  await held?.unsubscribe()
  const applicationServerKey = bytesOf(key)
  return worker.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey })
}

function take({ devices }) {
  push.devices = devices
  const kept = keptPush()
  const mine = devices.find((one) => one.id === kept?.id)
  push.on = !!mine
  if (mine) keepPush({ ...kept, works: !mine.trouble })
}

/** The row of this browser at the server, `{id, name, since, trouble}`; null while it is off. */
export const thisDevice = () => push.devices.find((one) => one.id === keptPush()?.id) || null

/** Tell the server of this browser; `was` is its id until now. */
async function register(key, was = keptPush()?.id || "") {
  const { state } = useAttentionPrefs()
  const { endpoint, keys } = (await subscribed(key)).toJSON()
  const { ended, told, given } = push
  const chosen = { ended, told, given }
  const wants = { waiting: state.notifyWaiting, ...chosen, preview: state.notificationPreview }
  const body = { key, words: await words(), ...wants }
  const device = await pushAPI.put({ endpoint, keys, ...body, was })
  keepPush({ id: device.id, ...chosen, works: !device.trouble })
  await keepForWorker({ ...body, was: device.id })
}

/** Leave the worker what it renews a subscription with that the browser changes while KT is closed. */
async function keepForWorker(body) {
  const cache = await caches.open(RENEWAL)
  if (!body) return cache.delete(RENEWAL)
  const headers = { "Content-Type": "application/json", ...hostHeaders(useHostsStore().loginHost) }
  await cache.put(RENEWAL, new Response(JSON.stringify({ headers, body })))
}

/** The id the worker gave this browser while KT was closed, or the one the page knows. */
async function newestId(kept) {
  const answer = await (await caches.open(RENEWAL)).match(RENEWAL)
  return (await answer?.json())?.body.was || kept.id
}

/** Show what this browser remembers, until the server has said what it knows. */
function takeWishes() {
  const kept = keptPush()
  push.on = !!kept
  for (const what of ["ended", "told", "given"]) push[what] = kept?.[what] ?? push[what]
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
  if (Notification.permission !== "granted") return
  // A new wish, also after it was switched off from elsewhere.
  await working(async () => register((await pushAPI.read()).key, ""))
}

async function leave() {
  const kept = keptPush()
  const id = kept && (await newestId(kept))
  keepPush(null)
  await keepForWorker(null)
  const worker = await readyNotices()
  await (await worker?.pushManager.getSubscription())?.unsubscribe()
  if (id) await pushAPI.remove(id)
}

export const switchPushOff = () => working(leave)

/** Whether it tells of `what`: `ended` for a turn the user asked for, `told` for a result of a Gems, `given` for a copy that somebody gave. */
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
    } else if (Notification.permission === "granted") await register(known.key)
    take(await pushAPI.read())
    sayHere()
  })
}
