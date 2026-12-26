import { ElMessage } from "element-plus"

import { useLocaleStore } from "@/platform/i18n/locale"
import { translate } from "@/platform/i18n/i18n"
import {
  applyExternalLinkRule as applyPublicExternalLinkRule,
  isBackendResourceUrl as isPublicBackendResourceUrl,
  isExternalUrl as isPublicExternalUrl,
  isImageUrl,
} from "./externalLinks.js"
import {
  hasDesktopHost,
  hostSupports,
  openExternalViaHost,
  openSandboxFile,
} from "@/platform/desktop/hostBridge.js"
import { inEditor, tellEditor } from "@/platform/desktop/vscode/editor"
import { inPhoneApp } from "@/platform/device/phoneApp"
import { pageOrigin } from "@/platform/hosts/pageOrigin"
import { loadPart } from "@/platform/pageVersion/lazyView"
import { downloadUrl } from "./download.js"

const SANDBOX_SCHEME = /^sandbox:/i
const SANDBOX_DATA_DIR = "/mnt/data/"
const HAS_ENDING = /^[^?#]*\.\w+(?:[?#]|$)/

/** Whether an app shows this page, a native shell, VS Code or that of a phone: such a page has no new tab. */
const embedded = () => hasDesktopHost() || inEditor() || inPhoneApp()

function currentOrigin() {
  if (typeof window === "undefined" || !window.location) return null
  return window.location.origin
}

/** `address` as a path when it names a file or an endpoint of the page's own server. */
function atPage(address) {
  const own = pageOrigin()
  return isPublicBackendResourceUrl(address, own)
    ? String(address).trim().replace(own, "")
    : address
}

export function isExternalUrl(href, origin = currentOrigin()) {
  return isPublicExternalUrl(href, origin)
}

/** Whether `href` is a same-origin backend file or endpoint, not a page of the app. */
export function isBackendResourceUrl(href, origin = currentOrigin()) {
  return isPublicBackendResourceUrl(href, origin)
}

export function applyExternalLinkRule(md) {
  return applyPublicExternalLinkRule(md, currentOrigin())
}

/**
 * Open `url` outside the app. A native shell or VS Code opens the system browser itself, and
 * the app of a phone does so for every address that is not its own;
 * `window.open` is only safe in a real browser, where it makes a new tab.
 */
export function openExternal(url) {
  if (typeof window === "undefined") return
  if (inEditor()) {
    tellEditor("browse", { url: String(url) })
    return
  }
  if (hasDesktopHost()) {
    void openExternalViaHost(url)
    return
  }
  if (inPhoneApp()) {
    window.location.assign(url)
    return
  }
  window.open(url, "_blank", "noopener,noreferrer")
}

/**
 * Show a backend file without leaving the app. A native shell shows an image
 * in the in-app viewer and saves any other file, also one the viewer did not load for; the system browser is not
 * used because it lacks the shell's session cookie. A browser opens a new tab.
 */
export async function openBackendResource(url) {
  if (typeof window === "undefined") return
  if (!embedded()) {
    window.open(url, "_blank", "noopener,noreferrer")
    return
  }
  if (isImageUrl(url)) {
    const viewer = await loadPart(() => import("./imageLightbox.js")).catch(() => null)
    if (viewer) viewer.openImageLightbox(url)
    else downloadUrl(url)
  } else if (HAS_ENDING.test(url)) downloadUrl(url)
  // The server says the name that the address does not.
  else downloadUrl(url, "")
}

function message(key) {
  let locale = "en"
  try {
    locale = useLocaleStore().locale || "en"
  } catch {
    locale = "en"
  }
  return translate(locale, key)
}

/** The path under `/mnt/data` that the `sandbox:` link `href` names, or ``null``. */
function sandboxDataPath(href) {
  const path = href.replace(SANDBOX_SCHEME, "")
  if (!path.startsWith(SANDBOX_DATA_DIR)) return null
  try {
    return decodeURIComponent(path.slice(SANDBOX_DATA_DIR.length)) || null
  } catch {
    return null
  }
}

/**
 * Open the file a model-written `sandbox:/mnt/data/...` link names. A shell
 * that supports it opens a viewable file with the system's default app;
 * otherwise, or when the shell refuses it, a short message is shown instead.
 */
async function openSandboxLink(href) {
  if (!hostSupports("open_sandbox_file")) {
    ElMessage.info(message("chat.link.sandboxDesktopOnly"))
    return
  }
  const path = sandboxDataPath(href)
  if (path && (await openSandboxFile(path))) return
  ElMessage.warning(message("chat.link.sandboxOpenFailed"))
}

/**
 * Keep the app window on the app. In a native shell every external anchor,
 * including `target="_blank"`, and every external `window.open` goes to the
 * system browser, because an embedded webview has no back button and may load
 * a new-window request into the app's own view. A same-origin backend file
 * link (`/api/...`) never replaces the app either: see `openBackendResource`.
 * A `sandbox:` link goes to `openSandboxLink`. An anchor marked
 * `data-kt-opens-itself` (a link of inline UI) is left to
 * its own click handler; the guard runs in the capture phase, before it.
 */
export function installExternalLinkGuard(root = typeof document === "undefined" ? null : document) {
  if (!root) return () => {}

  const onClick = (event) => {
    if (event.defaultPrevented) return
    if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey)
      return
    const anchor = event.target?.closest?.("a[href]")
    if (!anchor || anchor.hasAttribute("data-kt-opens-itself")) return
    const target = anchor.getAttribute("target")
    const leftToPlatform = target && target !== "_self" && !embedded()
    const href = atPage(anchor.getAttribute("href"))
    if (SANDBOX_SCHEME.test(href)) {
      event.preventDefault()
      void openSandboxLink(href)
      return
    }
    if (isBackendResourceUrl(href)) {
      if (anchor.hasAttribute("download") || leftToPlatform) return
      event.preventDefault()
      openBackendResource(new URL(href, window.location.href).href)
      return
    }
    if (leftToPlatform) return
    if (!isExternalUrl(href)) return
    event.preventDefault()
    openExternal(new URL(href, window.location.href).href)
  }

  const nativeOpen = window.open
  window.open = function open(address, ...rest) {
    const url = address && atPage(address)
    if (embedded() && url) {
      if (isExternalUrl(String(url))) {
        openExternal(new URL(String(url), window.location.href).href)
        return null
      }
      if (isBackendResourceUrl(String(url))) {
        openBackendResource(new URL(String(url), window.location.href).href)
        return null
      }
    }
    return nativeOpen.call(window, address, ...rest)
  }

  root.addEventListener("click", onClick, true)
  return () => {
    root.removeEventListener("click", onClick, true)
    window.open = nativeOpen
  }
}
