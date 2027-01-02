/**
 * Loads package UI extensions for the active host.
 *
 * On start and on every host or user switch it lists the host's UI
 * packages and registers their declared contributions. A package's
 * entry module, styles and message bundles load only when one of its
 * contributions first renders.
 */

import { markRaw, watch } from "vue"

import {
  provideContributionComponent,
  provideVoiceRecognizer,
  registerPackageContributions,
  unregisterAllContributions,
  openExtensionTab,
  contributionOverlayOptions,
} from "@/ext/host/registry"
import { BUILTIN_UI_PACKAGES } from "@/ext/builtin/index"
import { closeOwnerSocket } from "@/ext/host/frame/ownerSocket"
import { enableRuntimeCompiler } from "@/ext/host/runtimeCompiler"
import { SDK_VERSION, satisfiesRange } from "@/ext/sdk/version"
import { installCommandShortcuts } from "@/ext/kinds/actions/commands"
import { createPackageStorage, createPackagePreferences } from "@/ext/host/hostServices"
import {
  hideOverlay,
  isOverlayVisible,
  loadPlacements,
  showOverlay,
  toggleOverlay,
} from "@/ext/overlay/overlays"
import {
  restoreStartupVisibility,
  applyStartupFallbacks,
  consumeStartupFallback,
} from "@/ext/overlay/overlayStartup"
import { startWorkContextTracking } from "@/ext/host/work/workContext"
import { requestOptions } from "@/ext/host/requestOptions"
import { contributionKey, extState, findPackage, runtime } from "@/ext/kinds/state"
import {
  listVoiceRecognizers,
  loadVoiceRecognizer,
  removeVoiceRecognizersByPackage,
} from "@/ext/kinds/recognizers"
import { browserRecognizers } from "@/features/voice/recognizers"
import { inEditor } from "@/platform/desktop/vscode/editor"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useAuthStore } from "@/platform/hosts/auth"
import { useLocaleStore } from "@/platform/i18n/locale"
import api from "@/platform/api/api"
import { tablesAge } from "@/platform/ws/serverChanges/tables"
import { openSocket } from "@/platform/ws/wsUrl"

// ``__kt_auth_retry`` is the api.js retry flag: a 401 rejects instead of opening a login dialog.
const QUIET = { __kt_auth_retry: true }
const TOKEN_MARGIN_SECONDS = 60

/** A file of a package, asked for as the browser asks for its scripts and styles: with the
 * cookie of this address, by which an address for paired devices knows the device. */
async function fetchAsset(url) {
  const resp = await fetch(url, { credentials: "same-origin" })
  if (!resp.ok) throw new Error(`${resp.status} fetching ${url}`)
  return resp
}

const defaultDeps = {
  importModule: (url) => import(/* @vite-ignore */ url),
  enableCompiler: enableRuntimeCompiler,
  builtinPackages: () => BUILTIN_UI_PACKAGES,
  fetchJson: async (url) => (await fetchAsset(url)).json(),
  fetchText: async (url) => (await fetchAsset(url)).text(),
  now: () => Date.now() / 1000,
}
const deps = { ...defaultDeps }

/**
 * The kinds of a package that VS Code shows, each as a line that leads to the browser:
 * an extension of its stores runs no code that comes from the user's KT.
 */
const LINE_KINDS = new Set(["tab", "panel", "settings"])
const elsewhere = (record) => inEditor() && !record.builtin

const _pending = new Map()
// package -> { value, expiresAt } for the current host
const _tokens = new Map()
let _reloadGeneration = 0
// What the server listed last, as text; "" while that is not known.
let _listed = ""

/** Replace I/O seams (module import, compiler load, JSON fetch, clock); for tests. */
export function setLoaderDeps(overrides = {}) {
  Object.assign(deps, defaultDeps, overrides)
}

function hostBase() {
  return useHostsStore().activeHost?.url || ""
}

/** Identity of the backend + user the current extension set belongs to. */
export function currentHostKey() {
  const active = useHostsStore().activeHost
  if (!active) {
    const user = useAuthStore().sameOriginUser
    const identity = user?.id ?? user?.username
    return identity ? `same-origin|${identity}` : "same-origin"
  }
  return `${active.id}|${active.currentUser?.id ?? ""}`
}

function encodePath(path) {
  return String(path || "")
    .replace(/^\/+/, "")
    .split("/")
    .map(encodeURIComponent)
    .join("/")
}

/** URL of a file under a package's UI root, carrying an asset token. */
export function assetUrlFor(pkg, path, token) {
  return `${hostBase()}/api/ext/${encodeURIComponent(pkg)}/ui/${token}/${encodePath(path)}`
}

/** The ``srcdoc`` of a package's frame page, fetched with a fresh asset token. */
export async function loadFrameDocument(pkg) {
  const record = findPackage(pkg)
  if (!record?.frame) throw new Error(`${pkg}: the manifest declares no frame page`)
  const urlFor = (token) => assetUrlFor(pkg, record.frame, token)
  let token = await assetToken(pkg)
  let html
  try {
    html = await deps.fetchText(urlFor(token))
  } catch (_first) {
    token = await assetToken(pkg, { force: true })
    html = await deps.fetchText(urlFor(token))
  }
  const { buildFrameDocument } = await import("@/ext/host/frame/frameDocument")
  const full = new URL(urlFor(token), globalThis.location?.href || "http://localhost/")
  return buildFrameDocument(html, { base: new URL(".", full).href, origin: full.origin })
}

/** The package's asset token, minted again when near expiry or ``force``d. */
async function assetToken(pkg, { force = false } = {}) {
  const cached = _tokens.get(pkg)
  if (!force && cached && cached.expiresAt - deps.now() > TOKEN_MARGIN_SECONDS) {
    return cached.value
  }
  const hostKey = extState.hostKey
  const { data } = await api.post("/extensions/ui/asset-token", { package: pkg })
  if (extState.hostKey === hostKey)
    _tokens.set(pkg, { value: data.token, expiresAt: data.expires_at })
  return data.token
}

/** Renew every asset token that is within the refresh margin of expiring. */
export async function refreshAssetTokens() {
  const due = [..._tokens.entries()].filter(
    ([, t]) => t.expiresAt - deps.now() <= TOKEN_MARGIN_SECONDS,
  )
  await Promise.all(due.map(([pkg]) => assetToken(pkg, { force: true }).catch(() => null)))
}

function initialStatus(record) {
  if (record.error) return { status: "error", loadError: record.error }
  if (!record.enabled) return { status: "disabled", loadError: "" }
  if (!satisfiesRange(SDK_VERSION, record.sdk)) {
    return {
      status: "incompatible",
      loadError: `needs UI SDK ${record.sdk}; this dashboard has ${SDK_VERSION}`,
    }
  }
  return { status: "idle", loadError: "" }
}

function removeStyles() {
  if (typeof document === "undefined") return
  for (const el of document.querySelectorAll("link[data-kt-ext]")) el.remove()
}

function injectStyles(record, token) {
  if (typeof document === "undefined") return
  for (const style of record.styles || []) {
    const link = document.createElement("link")
    link.rel = "stylesheet"
    link.href = assetUrlFor(record.package, style, token)
    link.dataset.ktExt = record.package
    document.head.appendChild(link)
  }
}

function interpolate(text, params = {}) {
  return String(text).replace(/\{(\w+)\}/g, (_, name) => String(params[name] ?? `{${name}}`))
}

async function loadBundles(record, locales, token) {
  for (const locale of locales) {
    const path = record.i18n?.[locale]
    if (!path || record.bundles[locale]) continue
    try {
      record.bundles[locale] = await deps.fetchJson(assetUrlFor(record.package, path, token))
    } catch (err) {
      console.warn(`[ui-extensions] ${record.package}: message bundle ${locale} failed`, err)
      record.bundles[locale] = {}
    }
  }
}

function createHandle(record) {
  const pkg = record.package
  const hostKey = extState.hostKey
  const disposers = new Set()
  const abort = new AbortController()
  let disposed = false
  record.dispose = () => {
    if (disposed) return
    disposed = true
    abort.abort()
    for (const dispose of disposers) {
      try {
        dispose()
      } catch (error) {
        console.warn(`[ui-extensions] ${pkg}: cleanup failed`, error)
      }
    }
    disposers.clear()
    removeVoiceRecognizersByPackage(pkg)
  }
  const join = (path) => `/ext/${encodeURIComponent(pkg)}/${String(path || "").replace(/^\/+/, "")}`
  const options = (config) => requestOptions(pkg, config)
  const active = () => !disposed && findPackage(pkg) === record && extState.hostKey === hostKey
  const provide = (kind) => (id, component, options) => {
    if (!active()) return
    return provideContributionComponent(pkg, kind, id, component, options)
  }
  return {
    package: pkg,
    scopeKey: hostKey,
    sdkVersion: SDK_VERSION,
    signal: abort.signal,
    onDispose(callback) {
      if (disposed) callback()
      else disposers.add(callback)
      return () => disposers.delete(callback)
    },
    registerTab: provide("tab"),
    registerPanel: provide("panel"),
    registerRailGroup: provide("rail"),
    registerSettingsSection: provide("settings"),
    registerToolRenderer: provide("tool-renderer"),
    registerTriggerRenderer: provide("trigger-renderer"),
    registerWidgetRenderer: provide("widget"),
    registerOverlay: provide("overlay"),
    registerCommand: provide("command"),
    registerStatusItem: provide("status-item"),
    registerAction: provide("action"),
    registerMessageRenderer: provide("message-renderer"),
    registerMessageDecorator: provide("message-decorator"),
    registerTrayItem: provide("tray-item"),
    registerNotificationChannel: provide("notification-channel"),
    registerFileView: provide("file-view"),
    registerGraphBadge: provide("graph-badge"),
    registerGraphPanel: provide("graph-panel"),
    registerVoiceRecognizer(id, recognize, options) {
      if (!active()) return
      return provideVoiceRecognizer(pkg, id, recognize, abort.signal, options)
    },
    storage: createPackageStorage(pkg),
    preferences: createPackagePreferences(pkg),
    consumeStartupFallback: (id) =>
      extState.hostKey === hostKey &&
      findPackage(pkg) === record &&
      consumeStartupFallback(contributionKey(pkg, id), hostKey),
    isOverlayVisible: (id) => isOverlayVisible(contributionKey(pkg, id)),
    showOverlay: (id) => showOverlay(contributionKey(pkg, id)),
    hideOverlay: (id) => hideOverlay(contributionKey(pkg, id)),
    toggleOverlay: (id) => toggleOverlay(contributionKey(pkg, id)),
    api: {
      request: (config = {}) => api.request({ ...options(config), url: join(config.url) }),
      get: (path, config) => api.get(join(path), options(config)),
      delete: (path, config) => api.delete(join(path), options(config)),
      post: (path, data, config) => api.post(join(path), data, options(config)),
      put: (path, data, config) => api.put(join(path), data, options(config)),
      patch: (path, data, config) => api.patch(join(path), data, options(config)),
    },
    ws: (path, protocols) => openSocket(`/api${join(path)}`, protocols),
    t(key, params) {
      const locale = useLocaleStore().locale
      const text = record.bundles[locale]?.[key] ?? record.bundles.en?.[key]
      return text == null ? key : interpolate(text, params)
    },
    assetUrl(path) {
      const token = _tokens.get(pkg)?.value
      if (!token) throw new Error(`${pkg}: no asset token (package not loaded from this host)`)
      return assetUrlFor(pkg, path, token)
    },
    async freshAssetUrl(path) {
      const hostKey = extState.hostKey
      const assertActive = () => {
        if (extState.hostKey !== hostKey || findPackage(pkg) !== record)
          throw new Error(`${pkg}: extension is no longer active`)
      }
      assertActive()
      const token = await assetToken(pkg, { force: true })
      assertActive()
      return assetUrlFor(pkg, path, token)
    },
    openTab: (id) => openExtensionTab(`${pkg}/${id}`),
  }
}

async function loadPackage(pkg) {
  const record = findPackage(pkg)
  if (!record) throw new Error(`UI extension ${pkg} is not available on this host`)
  if (record.status === "loaded") return
  if (record.status === "disabled" || record.status === "incompatible" || record.error) {
    throw new Error(record.loadError || `UI extension ${pkg} is ${record.status}`)
  }
  const hostKey = extState.hostKey
  record.status = "loading"
  record.loadError = ""
  try {
    let mod
    if (record.builtin) {
      mod = await record.load()
    } else {
      let token = await assetToken(pkg)
      const locale = useLocaleStore().locale
      await loadBundles(record, [...new Set([locale, "en"])], token)
      if (!record.dev_url) injectStyles(record, token)
      await deps.enableCompiler()
      const entryUrl = (t) => record.dev_url || assetUrlFor(pkg, record.entry, t)
      try {
        mod = await deps.importModule(entryUrl(token))
      } catch (_first) {
        // A rejected token (e.g. expired, server restarted) gets one fresh retry.
        token = await assetToken(pkg, { force: true })
        mod = await deps.importModule(entryUrl(token))
      }
    }
    if (extState.hostKey !== hostKey || findPackage(pkg) !== record) return
    const register = typeof mod?.default === "function" ? mod.default : mod?.register
    if (typeof register !== "function")
      throw new Error(`${pkg}: entry exports no register(kt) function`)
    record.handle = markRaw(createHandle(record))
    await register(record.handle)
    if (extState.hostKey !== hostKey || findPackage(pkg) !== record) {
      record.dispose?.()
      return
    }
    record.status = "loaded"
  } catch (err) {
    record.dispose?.()
    record.status = "error"
    record.loadError = err?.message || String(err)
    throw err
  }
}

/** Load a package's entry once per host; a failed load may be retried. */
export function ensurePackageLoaded(pkg) {
  const key = `${extState.hostKey}\u0000${pkg}`
  if (!_pending.has(key)) {
    const promise = loadPackage(pkg).catch((err) => {
      _pending.delete(key)
      throw err
    })
    _pending.set(key, promise)
  }
  return _pending.get(key)
}

/** Drop every contribution, style and cached load of the current host. */
export function unloadUiExtensions() {
  for (const record of extState.packages) record.dispose?.()
  unregisterAllContributions()
  closeOwnerSocket({ forget: true })
  removeStyles()
  _pending.clear()
  _tokens.clear()
  extState.packages = []
}

async function listed() {
  const { data } = await api.get("/extensions/ui", QUIET)
  return data?.packages || []
}

/** Load the UI packages again if the server lists others than before; else nothing moves. */
export async function followUiPackages() {
  const generation = _reloadGeneration
  const found = await listed().catch(() => null)
  if (!found || generation !== _reloadGeneration || JSON.stringify(found) === _listed) return
  await reloadUiExtensions(found)
}

/**
 * Take over the active host's UI packages, `known` or as it lists them now; only the
 * newest overlapping call applies.
 */
export async function reloadUiExtensions(known = null) {
  const generation = ++_reloadGeneration
  const hostKey = currentHostKey()
  unloadUiExtensions()
  extState.hostKey = hostKey
  loadPlacements(hostKey)
  extState.loading = true
  extState.error = ""
  let found = known || []
  let error = ""
  if (!known)
    try {
      found = await listed()
    } catch (err) {
      error = err?.response?.data?.detail?.message || err?.message || String(err)
    }
  if (generation !== _reloadGeneration) return
  _listed = error ? "" : JSON.stringify(found)
  unregisterAllContributions()
  extState.error = error
  const builtins = deps
    .builtinPackages()
    .map((p) => ({ ...p, builtin: true, enabled: true, error: "" }))
  extState.packages = [...builtins, ...found].map((p) => ({
    ...p,
    ...initialStatus(p),
    handle: null,
    bundles: { ...(p.messages || {}) },
  }))
  if (
    !error &&
    extState.packages.some(
      (r) =>
        r.status === "idle" &&
        r.contributes.some((c) => contributionOverlayOptions(r, c)?.startupGroup),
    )
  ) {
    await restoreStartupVisibility(hostKey, () => generation === _reloadGeneration)
    if (generation !== _reloadGeneration) return
  }
  for (const record of extState.packages) {
    if (record.status !== "idle") continue
    if (elsewhere(record))
      record.contributes = record.contributes.filter(({ kind }) => LINE_KINDS.has(kind))
    registerPackageContributions(record)
  }
  if (!error) applyStartupFallbacks(hostKey)
  extState.loading = false
}

/** Enable, disable, or reset (``null``) a package's UI, then reload. */
export async function setUiExtensionEnabled(pkg, enabled) {
  await api.put(`/extensions/ui/${encodeURIComponent(pkg)}`, { enabled })
  await reloadUiExtensions()
}

let _started = false

/** Start the loader: follow host/user switches and locale changes. Idempotent. */
export function startUiExtensions() {
  if (_started) return
  _started = true
  startWorkContextTracking()
  installCommandShortcuts()
  browserRecognizers.list = listVoiceRecognizers
  browserRecognizers.load = loadVoiceRecognizer
  runtime.ensureLoaded = ensurePackageLoaded
  runtime.loadFrameDocument = loadFrameDocument
  watch(currentHostKey, () => reloadUiExtensions(), { immediate: true })
  watch(tablesAge, () => void followUiPackages())
  watch(
    () => useLocaleStore().locale,
    async (locale) => {
      const loaded = extState.packages.filter((r) => r.status === "loaded" && r.i18n?.[locale])
      for (const record of loaded)
        await loadBundles(record, [locale], await assetToken(record.package))
    },
  )
  setInterval(() => refreshAssetTokens(), TOKEN_MARGIN_SECONDS * 500)
}
