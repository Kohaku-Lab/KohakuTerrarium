/**
 * How notifications of a closed KT reach this device: a browser has a service worker and
 * the push service of its maker, the app of a phone does it itself (`Notices.java`).
 */

import { readyNotices } from "@/features/attention/store/noticeWorker"
import { appHands } from "@/platform/device/phoneApp"
import { hand, handAndHear, mayNotify } from "@/platform/device/phoneHands"

/** Where `public/notices-sw.js` finds what to renew a subscription with. */
const RENEWAL = "/kt-push-renewal"

const bytesOf = (key) =>
  Uint8Array.from(atob(key.replaceAll("-", "+").replaceAll("_", "/")), (c) => c.charCodeAt(0))

const sameKey = (subscription, key) => {
  const held = subscription.options?.applicationServerKey
  return !held || String(new Uint8Array(held)) === String(bytesOf(key))
}

const browser = {
  permission: () => Notification.permission,
  /** `{endpoint, keys}` for `key`, made anew when there is none or one for another key. */
  async subscribe(key) {
    const worker = await readyNotices()
    let held = await worker.pushManager.getSubscription()
    if (!held || !sameKey(held, key)) {
      await held?.unsubscribe()
      const applicationServerKey = bytesOf(key)
      held = await worker.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey })
    }
    return held.toJSON()
  },
  async unsubscribe() {
    const worker = await readyNotices()
    await (await worker?.pushManager.getSubscription())?.unsubscribe()
  },
  /** Leave `{headers, body}` for a subscription that changes while KT is closed; null: nothing. */
  async keep(renewal) {
    const cache = await caches.open(RENEWAL)
    if (renewal) await cache.put(RENEWAL, new Response(JSON.stringify(renewal)))
    else await cache.delete(RENEWAL)
  },
  /** The id the device got with such a change, "" for none. */
  async renewedAs() {
    const answer = await (await caches.open(RENEWAL)).match(RENEWAL)
    return (await answer?.json())?.body.was || ""
  },
  /** What such a device can do, for the server. */
  wants: () => ({}),
}

const app = {
  permission: mayNotify,
  async subscribe(key) {
    const { failed, endpoint, keys } = await handAndHear("noticesOn", { key }, "registered")
    // As a browser calls it that does not reach its push service.
    if (failed) throw Object.assign(new Error(failed), { name: "AbortError" })
    return { endpoint, keys }
  },
  unsubscribe: async () => hand("noticesOff"),
  keep: async (renewal) => hand("noticesKept", renewal || { body: null }),
  renewedAs: async () => hand("renewedAs").was || "",
  wants: ({ works }) => ({ answers: true, works }),
}

/** The way of this device. */
export const pushWay = () => (appHands() ? app : browser)
