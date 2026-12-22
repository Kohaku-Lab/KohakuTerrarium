/**
 * Components that load after the first screen.
 *
 * `lazyView` wraps a dynamic import. `prefetchViews` loads every one while the
 * page is idle, so a view opened later draws at once, as if it had been part
 * of the first load. `loadView` loads one now. A view that cannot load says so.
 */

import { defineAsyncComponent } from "vue"

import MissingPart from "@/components/chrome/update/MissingPart.vue"
import { partFailed } from "@/utils/pageVersion/pageVersion"

const RETRY_MS = 1000
const RETRIES = 3
const IDLE_TIMEOUT_MS = 2000

const views = []

/**
 * @param {() => Promise<{default: object}>} loader  dynamic import of the component
 * @param {{prefetch?: boolean | (() => boolean), missing?: object}} [opts]  whether `prefetchViews`
 *   loads it, asked at that time; `false` for a large library few pages open. `missing` shows when
 *   it cannot load
 */
export function lazyView(loader, { prefetch = true, missing = MissingPart } = {}) {
  const view = defineAsyncComponent({
    loader: async () => (await loader()).default,
    errorComponent: missing,
    async onError(error, retry, fail, attempts) {
      if ((await partFailed()) || attempts > RETRIES) fail(error)
      else setTimeout(retry, RETRY_MS * attempts)
    },
  })
  if (prefetch) views.push({ view, wanted: prefetch === true ? () => true : prefetch })
  return view
}

/** Load `view` now; a component that is not lazy is ready already. */
export async function loadView(view) {
  await view?.__asyncLoader?.()
}

const idle = () =>
  new Promise((resolve) => {
    if (typeof requestIdleCallback === "function")
      requestIdleCallback(resolve, { timeout: IDLE_TIMEOUT_MS })
    else setTimeout(resolve, 200)
  })

const pageLoaded = () =>
  document.readyState === "complete"
    ? Promise.resolve()
    : new Promise((resolve) => window.addEventListener("load", resolve, { once: true }))

/** Load every lazy view, one at a time, unless the browser asks to save data. */
export async function prefetchViews() {
  if (navigator.connection?.saveData) return
  await pageLoaded()
  for (const { view, wanted } of views) {
    if (!wanted()) continue
    await idle()
    await loadView(view).catch(() => {})
  }
}
