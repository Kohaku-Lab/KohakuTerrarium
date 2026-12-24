/**
 * Components that load after the first screen.
 *
 * `lazyView` wraps a dynamic import. `prefetchViews` loads every one while the
 * page is idle, so a view opened later draws at once, as if it had been part
 * of the first load. A view comes with all texts and icons. `loadView` loads one now,
 * `loadPart` code that is no view but shows one. A view that takes long shows that
 * it loads, and one that cannot load says so.
 */

import { defineAsyncComponent, h } from "vue"

import LoadingPart from "@/platform/pageVersion/LoadingPart.vue"
import { loadLaterTexts } from "@/platform/i18n/locales"
import { loadLaterIcons } from "@/platform/pageVersion/laterIcons"
import MissingPart from "@/platform/pageVersion/MissingPart.vue"
import { partFailed } from "@/platform/pageVersion/pageVersion"

const LOADING_AFTER_MS = 500
const RETRY_MS = 1000
const RETRIES = 3
const IDLE_TIMEOUT_MS = 2000

const views = []
/** What is being loaded because it is drawn or was asked for. */
const opening = new Set()
let ahead = false
const Nothing = () => null

/** What `loader`, a dynamic import, brings, once the texts and icons it may show are here. */
export const loadPart = (loader) =>
  Promise.all([loader(), loadLaterTexts(), loadLaterIcons()]).then(([module]) => module)

/** `part` inside the view's own `frame`, which is left the way the view is: by its `close` and `back`. */
const framed = (part, frame, frameProps) =>
  frame
    ? {
        inheritAttrs: false,
        setup: (_, { attrs }) => {
          const { onClose, onBack, depth = frameProps.depth } = attrs
          return () => h(frame, { ...frameProps, depth, onClose, onBack }, () => h(part))
        },
      }
    : part

/**
 * @param {() => Promise<{default: object}>} loader  dynamic import of the component
 * @param {{prefetch?: boolean | (() => boolean), early?: boolean, quiet?: boolean, frame?: object, frameProps?: object}} [opts]  whether `prefetchViews`
 *   loads it, asked at that time; `false` for a large library few pages open. `early` is for a
 *   part of the first screen (`FIRST_SCREEN` in `vite-view-chunks.mjs`), whose texts and icons are here. `frame` is the page
 *   or sheet the view brings along, drawn around what stands in for it. `quiet` draws nothing in
 *   its place, for a part that is mostly invisible
 */
export function lazyView(
  loader,
  { prefetch = true, early = false, quiet = false, frame = null, frameProps = {} } = {},
) {
  const view = defineAsyncComponent({
    loader() {
      const part = (early ? loader() : loadPart(loader)).then((module) => module.default)
      if (!ahead) {
        const done = () => opening.delete(part)
        opening.add(part)
        part.then(done, done)
      }
      return part
    },
    delay: LOADING_AFTER_MS,
    loadingComponent: quiet ? Nothing : framed(LoadingPart, frame, frameProps),
    errorComponent: quiet ? Nothing : framed(MissingPart, frame, frameProps),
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

function loadAhead(view) {
  ahead = true
  try {
    return loadView(view)
  } finally {
    ahead = false
  }
}

/**
 * Load every lazy view, one at a time, unless the browser asks to save data.
 * They wait for `first`, the view this page opens on, and for every view opened
 * meanwhile, so that it has the line to itself.
 */
export async function prefetchViews(first = null) {
  if (navigator.connection?.saveData) return
  await pageLoaded()
  await first
  for (const { view, wanted } of views) {
    if (!wanted()) continue
    await idle()
    while (opening.size) await Promise.allSettled(opening)
    await loadAhead(view).catch(() => {})
  }
}
