// Shows the notifications of KT where a page may not (Android) or while none is open (Web
// Push), and leads from one to its page.
// It keeps nothing and answers no request, so a new version of KT is never held back.

self.addEventListener("install", () => self.skipWaiting())
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()))

const at = (path) => new URL(path, self.registration.scope).href

async function show({ page, ...notice }) {
  const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true })
  // The one that was used last comes first.
  if (!windows.length) return self.clients.openWindow(page)
  windows[0].postMessage({ type: "kt-notice", page, ...notice })
  return windows[0].focus()
}

self.addEventListener("notificationclick", (event) => {
  event.notification.close()
  event.waitUntil(show(event.notification.data))
})

/** Take the notification `id` away; with a `title` this browser has to show something instead. */
async function close({ id, title }) {
  const shown = await self.registration.getNotifications({ tag: id })
  if (title && shown.length) {
    const data = { ...shown[0].data, settled: true }
    const icon = at("favicon.png")
    return self.registration.showNotification(title, { tag: id, silent: true, icon, data })
  }
  shown.forEach((notice) => notice.close())
}

async function open({ id, title, body, scope, asks, place }) {
  const page = at(place.length ? `?open=${place.map(encodeURIComponent).join("/")}` : "")
  const data = { id, scope, tab: "", page, asks, at: Date.now() }
  const icon = at("favicon.png")
  // The same message once more takes its place without a sound.
  const silent = (await self.registration.getNotifications({ tag: id })).length > 0
  return self.registration.showNotification(title, { body, icon, tag: id, silent, data })
}

self.addEventListener("push", (event) => {
  const message = event.data.json()
  event.waitUntil(message.do === "close" ? close(message) : open(message))
})

// Where the page leaves what to renew a subscription with, `{headers, body}`.
const RENEWAL = "/kt-push-renewal"
const AGAIN_MS = [0, 5_000, 30_000]
const pause = (ms) => new Promise((resolve) => setTimeout(resolve, ms))

/** Tell KT the new subscription `given`, or one made now, as the page would. */
async function renew(given) {
  const cache = await caches.open(RENEWAL)
  const kept = await (await cache.match(RENEWAL))?.json()
  if (!kept) return
  const { headers, body } = kept
  const applicationServerKey = body.key
  const subscription =
    given ||
    (await self.registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey }))
  const { endpoint, keys } = subscription.toJSON()
  const request = { method: "PUT", headers, body: JSON.stringify({ ...body, endpoint, keys }) }
  for (const wait of AGAIN_MS) {
    await pause(wait)
    const answer = await fetch(at("api/push/devices"), request).catch(() => null)
    if (!answer || answer.status >= 500) continue
    if (!answer.ok) return
    const was = (await answer.json()).id
    return cache.put(RENEWAL, new Response(JSON.stringify({ headers, body: { ...body, was } })))
  }
}

self.addEventListener("pushsubscriptionchange", (event) =>
  event.waitUntil(renew(event.newSubscription)),
)
