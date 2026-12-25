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
import { lineIsFree } from "@/platform/api/lineUse"
import { loadAllTexts, loadLaterTexts } from "@/platform/i18n/locales"
import { afterFirstList } from "@/platform/pageVersion/firstList"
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
 * @param {{prefetch?: boolean | (() => boolean), early?: boolean, beside?: boolean, next?: boolean, quiet?: boolean, frame?: object, frameProps?: object}} [opts]  whether `prefetchViews`
 *   loads it, asked at that time; `false` for a large library few pages open. `early` is for a
 *   part of the first screen (`FIRST_SCREEN` in `vite-view-chunks.mjs`), whose texts and icons are here. `beside`
 *   is for what stands beside the first list and comes after it. `frame` is the page
 *   or sheet the view brings along, drawn around what stands in for it. `quiet` draws nothing in
 *   its place, for a part that is mostly invisible. `next` is what people open first: it is
 *   loaded ahead before the others and does not wait for a quiet line
 */
export function lazyView(
  loader,
  {
    prefetch = true,
    early = false,
    beside = false,
    next = false,
    quiet = false,
    frame = null,
    frameProps = {},
  } = {},
) {
  const view = defineAsyncComponent({
    loader() {
      const load = () => (early ? loader() : loadPart(loader))
      const part = (beside ? afterFirstList().then(load) : load()).then((module) => module.default)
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
  if (prefetch) views.push({ view, next, wanted: prefetch === true ? () => true : prefetch })
  return view
}

/** Has `prefetchViews` call `loader` as well, for a part that is no view. */
export const alsoAhead = (loader) =>
  void views.push({ view: { __asyncLoader: loader }, wanted: () => true })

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
 * meanwhile and what it asks the server, so that it has the line to itself.
 */
export async function prefetchViews(first = null) {
  if (navigator.connection?.saveData) return
  await pageLoaded()
  await Promise.all([first, afterFirstList()])
  const others = () => opening.size && Promise.allSettled(opening)
  for (const { view } of views.filter(({ next }) => next)) {
    await others()
    await loadAhead(view).catch(() => {})
  }
  for (const { view, wanted, next } of views) {
    if (next || !wanted()) continue
    await idle()
    do {
      while (opening.size) await others()
      await lineIsFree()
    } while (opening.size)
    await loadAhead(view).catch(() => {})
  }
  await loadAllTexts().catch(() => {})
}
