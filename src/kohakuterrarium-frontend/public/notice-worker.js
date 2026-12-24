// Shows the notifications of KT's page in browsers that let only a worker do it, and brings
// the page back when one is clicked. It answers no requests and keeps nothing.

self.addEventListener("message", (event) => {
  const { notice, title, body } = event.data || {}
  if (!title) return
  const data = { notice, page: event.source?.id }
  event.waitUntil(self.registration.showNotification(title, { body, data, icon: "/favicon.png" }))
})

self.addEventListener("notificationclick", (event) => {
  event.notification.close()
  event.waitUntil(open(event.notification.data || {}))
})

async function open({ notice, page }) {
  const asked = page && (await self.clients.get(page))
  if (!asked) return self.clients.openWindow("/")
  asked.postMessage({ notice })
  return asked.focus()
}
