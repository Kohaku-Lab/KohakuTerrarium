/**
 * A notification of the browser. Phones and tablets show one only through a worker,
 * `public/notice-worker.js`; every other browser shows it for the page itself.
 */

const WORKER = "/notice-worker.js"
// A folder without pages: the worker has no say in how a page is loaded.
const SCOPE = "/notices/"

const opens = new Map()
let count = 0
let started = null

async function startWorker() {
  const { serviceWorker } = navigator
  serviceWorker.addEventListener("message", ({ data }) => {
    opens.get(data?.notice)?.()
    opens.delete(data?.notice)
  })
  serviceWorker.startMessages()
  const registration = await serviceWorker.register(WORKER, { scope: SCOPE })
  const worker = registration.active || registration.waiting || registration.installing
  if (worker.state !== "activated")
    await new Promise((resolve) =>
      worker.addEventListener("statechange", () => worker.state === "activated" && resolve()),
    )
  return worker
}

async function showByWorker(title, body, open) {
  if (!navigator.serviceWorker) return
  started ||= startWorker()
  try {
    const worker = await started
    const notice = ++count
    opens.set(notice, open)
    worker.postMessage({ notice, title, body })
  } catch {
    started = null
  }
}

/** Show `title` and `body`; a click on the notification brings the page back and calls `open`. */
export function showBrowserNotice({ title, body }, open) {
  if (!window.matchMedia?.("(pointer: coarse)").matches) {
    try {
      const notification = new Notification(title, { body })
      notification.onclick = () => {
        window.focus()
        open()
        notification.close()
      }
      return
    } catch {
      // This browser leaves notifications to a worker.
    }
  }
  void showByWorker(title, body, open)
}
