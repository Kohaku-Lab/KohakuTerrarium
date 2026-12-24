// Shows the notifications of KT where a page may not (Android), and leads from one to its page.
// It keeps nothing and answers no request, so a new version of KT is never held back.

self.addEventListener("install", () => self.skipWaiting())
self.addEventListener("activate", (event) => event.waitUntil(self.clients.claim()))

async function show({ page, ...notice }) {
  const windows = await self.clients.matchAll({ type: "window", includeUncontrolled: true })
  // The one that was used last comes first.
  if (!windows.length) return self.clients.openWindow(page)
  windows[0].postMessage({ type: "kt-notice", ...notice })
  return windows[0].focus()
}

self.addEventListener("notificationclick", (event) => {
  event.notification.close()
  event.waitUntil(show(event.notification.data))
})
