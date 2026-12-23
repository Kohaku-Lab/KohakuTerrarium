/**
 * Whether the server has another build of this page than the one that runs.
 *
 * `index.html` names the scripts of the start; another build names others. It
 * is read when the change feed is back after an outage, and when a part of the
 * page cannot load. Any other answer (a server that is down, a login page, the
 * dev server) says nothing about the version.
 */

import { computed, ref } from "vue"

export const SERVER_BACK = "kt:server-back"

const TITLE = "KohakuTerrarium"
const BUILT_SCRIPT = /^\/assets\/[\w.-]+\.js$/
const TIMEOUT_MS = 10000

const newest = ref("")
const dismissed = ref("")
let asking = null

/** The start scripts a built KohakuTerrarium page names, as one text, or "". */
export function startScripts(page) {
  const scripts = [...page.querySelectorAll('script[type="module"][src]')]
    .map((script) => script.getAttribute("src"))
    .filter((src) => BUILT_SCRIPT.test(src))
  return page.getElementById("app") ? scripts.join(" ") : ""
}

async function servedScripts() {
  try {
    const response = await fetch("/", {
      cache: "no-store",
      headers: { Accept: "text/html" },
      signal: AbortSignal.timeout(TIMEOUT_MS),
    })
    if (!response.ok || !response.headers.get("content-type")?.includes("text/html")) return ""
    const page = new DOMParser().parseFromString(await response.text(), "text/html")
    return page.title === TITLE ? startScripts(page) : ""
  } catch {
    return ""
  }
}

async function ask() {
  const own = startScripts(document)
  const served = own && (await servedScripts())
  if (served) newest.value = served === own ? "" : served
  return Boolean(newest.value)
}

/** Ask the server; true when it has another build. */
export function checkPageVersion() {
  asking ??= ask().finally(() => (asking = null))
  return asking
}

/** A part of the page did not load; true when that is because the server has another build. */
export async function partFailed() {
  const old = await checkPageVersion()
  if (old) dismissed.value = ""
  return old
}

/** Whether another build is known of. */
export const pageIsOld = computed(() => Boolean(newest.value))

/** Whether to tell the user about it. */
export const updateNotice = computed(() => pageIsOld.value && newest.value !== dismissed.value)

/** Say nothing more about this build until a part cannot load. */
export function dismissUpdate() {
  dismissed.value = newest.value
}

/** Start listening; returns the function that stops. */
export function watchPageVersion() {
  window.addEventListener(SERVER_BACK, checkPageVersion)
  window.addEventListener("vite:preloadError", partFailed)
  return () => {
    window.removeEventListener(SERVER_BACK, checkPageVersion)
    window.removeEventListener("vite:preloadError", partFailed)
  }
}
