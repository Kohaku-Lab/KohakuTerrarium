/**
 * Notifications through a service worker (`public/notices-sw.js`): the only ones a browser
 * on a phone shows, and the only ones while no page is open. The worker tells the page which
 * one was tapped, or opens the page anew when the phone had closed it. The app of a phone
 * shows its own.
 */

import { appHands } from "@/platform/device/phoneApp"

const FILE = `${import.meta.env.BASE_URL}notices-sw.js`
// Where a browser may still hold another worker of KT for notifications.
const UNUSED_SCOPE = "/notices/"
const KEPT = 50

// By the id of the notification: what it was about.
const shown = new Map()

const container = () => (window.isSecureContext && navigator.serviceWorker) || null

/** Call `open({event, scope, tab, asks, page})` for each tap; `event` only when this page showed it. Returns the end of it. */
export function onNoticeTapped(open) {
  const workers = container()
  if (!workers) return () => {}
  const heard = ({ data }) => {
    if (data?.type === "kt-notice") open({ ...data, event: shown.get(data.id) })
  }
  workers.addEventListener("message", heard)
  return () => workers.removeEventListener("message", heard)
}

/** Have the worker ready before the first notification; the page may be asleep by then. */
export async function readyNotices() {
  const workers = container()
  if (!workers) return null
  await workers.register(FILE)
  const held = await workers.getRegistrations()
  const unused = held.filter(({ scope }) => new URL(scope).pathname === UNUSED_SCOPE)
  await Promise.all(unused.map((one) => one.unregister()))
  return workers.ready
}

/** Show `event` with these words; a second one about the same takes the place of the first. */
export async function showNotice(title, body, event) {
  const worker = await readyNotices()
  if (!worker) return
  const { scope = "", tab = "" } = event
  const asks = event.kind === "waiting-input" ? event.eventId : ""
  const id = event.eventId || crypto.randomUUID()
  shown.set(id, event)
  if (shown.size > KEPT) shown.delete(shown.keys().next().value)
  const names = asks ? ["waiting", asks, scope] : ["session", scope]
  const place = scope ? `?open=${names.map(encodeURIComponent).join("/")}` : ""
  const page = `${import.meta.env.BASE_URL}${place}`
  const icon = `${import.meta.env.BASE_URL}favicon.png`
  await worker.showNotification(title, {
    body,
    icon,
    tag: id,
    data: { id, scope, tab, page, asks, at: Date.now() },
  })
}

async function closeThose(isMeant) {
  if (appHands()) {
    const { hand } = await import("@/platform/device/phoneHands")
    const ids = (hand("shown").notices || []).filter(isMeant).map(({ id }) => id)
    if (ids.length) hand("clear", { ids })
    return
  }
  const worker = await container()?.getRegistration?.()
  for (const notice of (await worker?.getNotifications?.()) || [])
    if (notice.data && isMeant(notice.data)) notice.close()
}

/** Take away the notifications of questions that are over, also those of an earlier page. */
export const clearNotices = (isOver) =>
  closeThose(({ asks, scope, at }) => asks && isOver(asks, scope, at))

/** Take away the notifications of copies that somebody gave, but for the `unseen` ones. */
export const clearGiven = (unseen) =>
  closeThose(({ id }) => id?.startsWith("given:") && !unseen.has(id.slice("given:".length)))

/** Take away what says that something is over, and what tells of the end of a turn in `sessions`. */
export const clearSettled = (sessions) =>
  closeThose(({ asks, scope, settled }) => settled || (!asks && sessions.includes(scope)))
