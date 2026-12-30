<template>
  <!--
    AppFrame: the kt.app renderer. Runs one HTML document in a sandboxed
    frame (scripts, forms and downloads, opaque origin, CSP first in the srcdoc)
    and connects it to the widget host through the bridge in appBridge.js.
    Without a host (a user-pinned HTML block) the frame gets no bridge;
    ``bridge`` forces one without an agent (inline ``<html>``: size, theme,
    viewport and links, but no ``kt.send`` or saved state).
    ``bar`` false leaves the toolbar to the parent, except in full screen.
    Full screen keeps the same iframe element, so the app never reloads.
  -->
  <div ref="shell" class="app-frame" :class="{ 'app-frame-fill': fill, 'app-frame-max': overlay, 'app-frame-native-full': nativeFull }" data-test="app-frame">
    <div v-if="bar || maximized" class="app-frame-bar" :class="{ 'app-frame-bar-hosted': Boolean(host) && !maximized }" data-test="app-frame-bar">
      <span class="app-frame-title" :title="appTitle">{{ appTitle }}</span>
      <button type="button" class="app-frame-btn" :title="t('app.reload')" :disabled="srcdoc === null" data-test="app-frame-reload" @click="reload"><span class="i-carbon-renew" /></button>
      <button type="button" class="app-frame-btn" :title="t('app.source')" :disabled="sourceHtml === null" data-test="app-frame-source" @click="sourceOpen = true"><span class="i-carbon-code" /></button>
      <button v-if="!inPhone" type="button" class="app-frame-btn" :title="t('app.openTab')" :disabled="sourceHtml === null" data-test="app-frame-tab" @click="openInTab"><span class="i-carbon-new-tab" /></button>
      <button v-if="!maximized" type="button" class="app-frame-btn" :title="t('app.fullscreen')" :disabled="srcdoc === null" data-test="app-frame-fullscreen" @click="enterFullscreen"><span class="i-carbon-maximize" /></button>
      <button v-else type="button" class="app-frame-btn app-frame-exit" :title="t('app.exitFullscreen')" data-test="app-frame-exit" @click="exitFullscreen"><span class="i-carbon-minimize" /> {{ t("app.exitFullscreen") }}</button>
    </div>
    <div v-if="failureLines.length" class="app-frame-error" role="alert" data-test="app-frame-error">
      <button type="button" class="app-frame-error-line" :title="t('app.scriptError', { error: failureLines[0] })" :aria-expanded="failuresOpen" data-test="app-frame-error-toggle" @click="failuresOpen = !failuresOpen">
        <span class="i-carbon-warning-alt app-frame-error-icon" />
        <span class="app-frame-error-text" :class="{ 'is-whole': blocked.length }">{{ failureLines[0] }}</span>
        <span v-if="failureLines.length > 1 && !failuresOpen" class="app-frame-error-more" data-test="app-frame-error-more">+{{ failureLines.length - 1 }}</span>
        <span v-if="errorNote && !failuresOpen && !blocked.length" class="app-frame-error-note" data-test="app-frame-error-note">{{ errorNote }}</span>
      </button>
      <span v-if="blocked.length" class="app-frame-allow">
        <button type="button" class="kt-tap-around" :title="t('app.allowHint', { hosts: blocked.join(', ') })" data-test="app-frame-allow" @click="allow(false)">{{ t("app.allowHere") }}</button>
        <button type="button" class="kt-tap-around" :title="t('app.allowAlwaysHint', { hosts: blocked.join(', ') })" data-test="app-frame-allow-always" @click="allow(true)">{{ t("app.allowAlways") }}</button>
      </span>
      <button type="button" class="app-frame-btn" :title="t('app.dismiss')" :aria-label="t('app.dismiss')" data-test="app-frame-error-dismiss" @click="dismissFailures"><span class="i-carbon-close" /></button>
      <div v-if="failuresOpen" class="app-frame-error-all" data-test="app-frame-error-all">
        <div v-for="line in failureLines.slice(1)" :key="line">{{ line }}</div>
        <p v-if="errorNote">{{ errorNote }}</p>
      </div>
    </div>
    <div v-if="unsent && host?.awayAt" class="app-frame-notice" role="status" data-test="app-frame-waits">{{ t("interaction.whenBack", { machine: host.awayAt }) }}</div>
    <div v-else-if="unsent && host?.wake" class="app-frame-notice" role="status" data-test="app-frame-asleep">
      {{ t("pearl.asleep") }} <button type="button" class="app-frame-wake" data-test="app-frame-wake" @click="host.wake()">{{ t("pearl.openSession") }}</button>
    </div>
    <div v-else-if="unsent && host?.given" class="app-frame-notice" role="status" data-test="app-frame-given">{{ t("give.noCreature") }}</div>
    <div ref="stage" class="app-frame-stage">
      <div v-if="loadError" class="app-frame-notice text-coral" data-test="app-frame-load-error">{{ t("app.loadError", { error: loadError }) }}</div>
      <div v-else-if="srcdoc === null" class="app-frame-notice text-warm-400">{{ t("app.loading") }}</div>
      <iframe v-else :key="frameKey" ref="frame" class="app-frame-iframe" :title="appTitle" :sandbox="inPhone || folder ? NO_SAVING_SANDBOX : SANDBOX" referrerpolicy="no-referrer" :srcdoc="srcdoc" :style="frameStyle" data-test="app-frame-iframe" @load="askForPlace" @mouseenter="bridge.setHovering(true)" @mouseleave="bridge.setHovering(false)" @focus="bridge.noteInteraction()" />
    </div>
    <el-dialog v-model="sourceOpen" :title="t('app.sourceTitle', { title: appTitle })" width="min(860px, 94%)" append-to-body data-test="app-frame-source-dialog">
      <pre class="app-frame-source">{{ sourceHtml }}</pre>
    </el-dialog>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { ElDialog } from "element-plus"

import api from "@/platform/api/api"
import { inEditor, tellEditor } from "@/platform/desktop/vscode/editor"
import { inPhoneApp } from "@/platform/device/phoneApp"
import { isBackendResourceUrl, isExternalUrl, openBackendResource, openExternal } from "@/platform/links/openLinks"
import { useWindowBack } from "@/platform/navigation/windowBack"
import { useI18n } from "@/platform/i18n/i18n"
import { useMediaResolver } from "@/features/markdown/media/mediaResolver"

import { createAppBridge, NEEDS_CLICK, NOT_SENT } from "./appBridge.js"
import { NO_SAVING_SANDBOX, SANDBOX, buildSrcdoc, buildTabPage, cleanHosts, pieceText, readTheme } from "./appDocument.js"
import { pageFeed } from "./page/arrivingPage.js"
import { gemsReady, wantsGems } from "./page/gems/gems.js"
import { usePageHostsStore } from "./page/pageHosts.js"
import { createPagePictures, readable } from "./page/pagePictures.js"
import { usePageFiles } from "./page/pageFiles.js"

const CHAT_MAX_VH = 70
const MAX_FAILURES = 50
const TAB_URL_LIFETIME_MS = 60_000
// The app of a phone has no tabs.
const inPhone = inPhoneApp()

const props = defineProps({
  widget: { type: Object, default: null },
  host: { type: Object, default: null },
  html: { type: String, default: null },
  title: { type: String, default: "" },
  fill: { type: Boolean, default: false },
  bridge: { type: Boolean, default: null },
  fixedHeight: { type: Number, default: null },
  bar: { type: Boolean, default: true },
  // In the place of `html`: a page whose text is still on its way (see `arrivingPage`).
  arriving: { type: Object, default: null },
  // Hosts the document may load from, when no agent is connected.
  allowedHosts: { type: Array, default: null },
  // The user can point at a place in a `pointable` document, and does while `pointing`.
  pointable: { type: Boolean, default: false },
  pointing: { type: Boolean, default: false },
  // For the page of a file: what it loads from the folder it lies in (see `openPageFolder`).
  folder: { type: Object, default: null },
})
// `pointed`: what the page reports of the place, or null when the user gave up.
// `openFile`: `{path, hash}`, a file below the `folder` that the page leads to, or with
// `elsewhere` one by its whole path; `folderGone`: the
// server gives nothing from that folder any more. `shown`: something of an `arriving` page can be seen.
const emit = defineEmits(["pointed", "openFile", "folderGone", "shown"])

const { t } = useI18n()

const shell = ref(null)
const stage = ref(null)
const frame = ref(null)
const srcdoc = ref(null)
const sourceHtml = ref(null)
const frameKey = ref(0)
const loadError = ref("")
// The different errors of the running document, `{message, line, from}`; `from` is `{host, closed}` when
// nothing loads from that host, which the user cannot allow when it is `closed`.
const failures = ref([])
const errorNote = computed(() => (props.host?.pageErrors?.told() ? t("app.errorTold") : ""))
// How many of them the user has put away.
const dismissed = ref(0)
const failuresOpen = ref(false)
const shownFailures = computed(() => failures.value.slice(dismissed.value))
const mayBeAllowed = ({ from }) => !!from && !from.closed && cleanHosts([from.host]).length > 0
// The hosts that the user may allow; one line names them all, before the other errors.
const blocked = computed(() => [...new Set(shownFailures.value.filter(mayBeAllowed).map(({ from }) => from.host))])
const failureLines = computed(() => {
  const others = shownFailures.value.filter((one) => !mayBeAllowed(one)).map(failureText)
  return blocked.value.length ? [t("app.notAllowed", { hosts: blocked.value.join(", ") }), ...others] : others
})
// Whether the page wanted to send something that could not go out.
const unsent = ref(false)
const height = ref(240)
const theme = ref(readTheme())
const nativeFull = ref(false)
const overlay = ref(false)
const sourceOpen = ref(false)
const stageSize = ref({ width: 0, height: 0 })

const spec = computed(() => props.widget?.spec || {})
const appTitle = computed(() => props.widget?.title || props.title || "App")
const fill = computed(() => props.fill || props.widget?.surface === "canvas")
const maximized = computed(() => nativeFull.value || overlay.value)
const mode = computed(() => (maximized.value ? "fullscreen" : fill.value ? "canvas" : "chat"))
const frameStyle = computed(() => {
  if (fill.value || maximized.value) return { height: "100%" }
  return { height: `${props.fixedHeight ?? height.value}px`, maxHeight: `${CHAT_MAX_VH}vh` }
})
const withBridge = computed(() => props.bridge ?? Boolean(props.host))
const viewport = computed(() => ({ ...stageSize.value, mode: mode.value }))

function initPayload() {
  return {
    widgetId: props.widget?.id || "",
    title: appTitle.value,
    data: spec.value.data ?? null,
    state: props.widget?.state || {},
    theme: theme.value,
    viewport: viewport.value,
    locale: globalThis.navigator?.language || "en",
    ...(props.folder ? { folder: { ...files.inFrame(), saves: !inPhone } } : {}),
  }
}

function srcdocFor(html, init, pointable = false) {
  const hosts = props.allowedHosts || (props.host ? spec.value.allowed_hosts : [])
  const openHosts = [...pageHosts.of(props.widget?.id), ...allowedHere]
  return buildSrcdoc({ html, hosts, openHosts, init, theme: theme.value, bridge: withBridge.value, pointable, inPhone, folder: props.folder && files.inFrame(), arriving: html === null })
}

// The hosts allowed for a page that has no id to keep them by.
const allowedHere = []
const pageHosts = usePageHostsStore()

/** Let the page load from the hosts it wanted and send to them, or all pages from now on, and run it again. */
async function allow(always) {
  const hosts = cleanHosts(blocked.value)
  const page = props.widget?.id
  if (!always && !page) allowedHere.push(...hosts)
  else {
    try {
      await (always ? pageHosts.allowAlways(hosts) : pageHosts.allowFor(page, hosts))
    } catch {
      // It holds until this page of KT is closed.
      allowedHere.push(...hosts)
    }
  }
  // The creature has read that nothing loads from them.
  props.host?.pageErrors?.failed({ message: `no longer blocked, the user allowed it: ${hosts.join(", ")}`, line: 0, sent: false })
  reload()
}

// Built once per document version; later data, state, theme and viewport
// changes go over the bridge so the running app keeps its own state.
function setDocument(html) {
  sourceHtml.value = html
  srcdoc.value = srcdocFor(html, initPayload(), props.pointable)
}

// What the page may ask for: pictures it names itself, in its text or its data.
const saidIn = (html) => readable(`${html}${JSON.stringify(spec.value.data ?? "")}`)
const said = computed(() => saidIn(sourceHtml.value))
const isInText = (address) => (sourceHtml.value === null && props.arriving ? saidIn(props.arriving.text()) : said.value).replaceAll("&amp;", "&").includes(address)
const pictures = createPagePictures(useMediaResolver(), (name) => said.value.includes(name))

const files = usePageFiles(() => props.folder, { showFailure, openFile: (file) => emit("openFile", file), comeBack: () => reload(), renew: () => emit("folderGone") })

const bridge = createAppBridge({
  getFrame: () => frame.value,
  getWidget: () => props.widget,
  host: props.host,
  getInit: initPayload,
  onError: (message, line, sent, from, quiet) => {
    // The line above the page says it in the user's words.
    if (message === NOT_SENT && (props.host?.awayAt || props.host?.wake || props.host?.given)) return
    props.host?.pageErrors?.failed({ message, line, sent })
    if (message === NEEDS_CLICK || quiet) return
    showFailure({ message, line, from })
  },
  onUnsent: () => {
    unsent.value = true
  },
  onResize: (h) => {
    height.value = Math.max(80, Math.ceil(h))
  },
  getPicture,
  onPointed: (place) => {
    if (props.pointing) emit("pointed", place)
  },
  openLink,
  onFile: files.heard,
  onNext: giveNext,
  onShown: () => emit("shown"),
})

// In the app of a phone an address of KT itself opens in this very page, or is saved: only the user does that.
function openLink(url) {
  if (props.folder && !isInText(url)) {
    // It could carry what the page read of its folder, so its host has to be allowed first.
    const { host } = new URL(url)
    if (![...pageHosts.of(props.widget?.id), ...allowedHere].includes(host)) return showFailure({ message: host, line: 0, from: { host, closed: false } })
  }
  if (inPhone && !isExternalUrl(url)) {
    if (!bridge.recentlyUsed()) return
    if (isBackendResourceUrl(url)) return openBackendResource(url)
  }
  openExternal(url)
}

function showFailure(failure) {
  const known = failures.value.some((one) => one.message === failure.message && one.line === failure.line)
  if (!known && failures.value.length < MAX_FAILURES) failures.value.push(failure)
}

// The creature is told of a picture that it named wrongly; the user also of one that cannot be read now.
async function getPicture(path) {
  try {
    // It may be named in what is still to come.
    await props.arriving?.whole
    const found = await pictures.get(path)
    files.isShown(path)
    return found
  } catch (error) {
    // The server says it of one in the folder.
    if (files.isBeside(path)) throw error
    const gone = ["missing", "outside", "unnamed"].includes(error.code)
    const message = gone ? `${path}: ${error.message}` : error.userText
    if (gone) props.host?.pageErrors?.failed({ message, line: 0, sent: false })
    if (message) showFailure({ message, line: 0 })
    throw error
  }
}

function failureText({ message, line, from, file }) {
  if (file) return files.why(file)
  if (from) return t("app.notLoaded", { host: from.host })
  const text = message.replace(/^Uncaught (?:\(in promise\) )?/, "")
  return line ? t("app.errorAtLine", { line, message: text }) : text
}

function askForPlace() {
  if (props.pointable) bridge.notify("kt/point", { on: props.pointing })
}
watch(() => props.pointing, askForPlace)

async function gemsFor(html) {
  try {
    await gemsReady(html)
  } catch (err) {
    showFailure({ message: err?.message || String(err), line: 0 })
  }
}

// What the frame of an `arriving` page gets of it, each time that it runs from the start.
let hasGems = false
const feed =
  props.arriving &&
  pageFeed(props.arriving, async ({ text, framed }) => {
    await gemsFor(text)
    // Without the server the page still shows.
    const names = await files.reachMore(text).catch(() => ({}))
    const shown = pieceText(text, props.folder && files.inFrame(), { framed, hasGems })
    hasGems ||= wantsGems(text)
    return { text: shown, names }
  })

async function giveNext(asked) {
  const more = await feed?.(asked)
  if (!more) return
  bridge.hand("kt/piece", more)
  if (!more.next) emit("shown")
}

function showArriving() {
  srcdoc.value = srcdocFor(null, initPayload(), props.pointable)
  void props.arriving.whole.then((html) => (sourceHtml.value = html))
}

async function dressAndShow(html) {
  await gemsFor(html)
  // Without the server the page still shows.
  await files.reach(html).catch(() => {})
  setDocument(html)
}

async function loadDocument() {
  loadError.value = ""
  await pageHosts.ready()
  if (props.arriving) return showArriving()
  if (typeof props.html === "string") {
    return dressAndShow(props.html)
  }
  if (typeof spec.value.html === "string") {
    return dressAndShow(spec.value.html)
  }
  const url = spec.value.document_url
  if (typeof url !== "string" || !url.startsWith("/api/sessions/")) {
    loadError.value = "the app has no document"
    return
  }
  try {
    const resp = await api.get(url.slice(4), { responseType: "text" })
    await dressAndShow(String(resp.data ?? ""))
  } catch (err) {
    loadError.value = err?.message || String(err)
  }
}

function dismissFailures() {
  dismissed.value = failures.value.length
  failuresOpen.value = false
}

function forgetFailures() {
  failures.value = []
  dismissFailures()
}

function reload() {
  if (srcdoc.value === null) return
  forgetFailures()
  files.forget()
  if (props.arriving) srcdoc.value = srcdocFor(null, initPayload(), props.pointable)
  else setDocument(sourceHtml.value)
  frameKey.value += 1
}

async function enterFullscreen() {
  const el = shell.value
  if (el?.requestFullscreen && globalThis.document?.fullscreenEnabled !== false) {
    try {
      await el.requestFullscreen()
      return
    } catch {
      /* the overlay below takes over */
    }
  }
  overlay.value = true
}

async function exitFullscreen() {
  overlay.value = false
  if (nativeFull.value && globalThis.document?.exitFullscreen) {
    try {
      await globalThis.document.exitFullscreen()
    } catch {
      nativeFull.value = false
    }
  }
}

useWindowBack(exitFullscreen, maximized)

function onFullscreenChange() {
  nativeFull.value = Boolean(shell.value) && globalThis.document?.fullscreenElement === shell.value
}

function onKeydown(event) {
  if (overlay.value && event.key === "Escape") exitFullscreen()
}

function openInTab() {
  if (sourceHtml.value === null) return
  const init = { ...initPayload(), viewport: { width: 0, height: 0, mode: "tab" }, files: pictures.loaded }
  const page = buildTabPage({ srcdoc: srcdocFor(sourceHtml.value, init), title: appTitle.value, init, folder: init.folder, html: sourceHtml.value })
  // The tab ends the address itself.
  void props.folder?.share()
  if (inEditor()) return tellEditor("show-html", { title: appTitle.value, html: page })
  const url = URL.createObjectURL(new Blob([page], { type: "text/html" }))
  globalThis.open?.(url, "_blank", "noopener")
  setTimeout(() => URL.revokeObjectURL(url), TAB_URL_LIFETIME_MS)
}

function onMessage(event) {
  bridge.handleMessage(event)
}

let themeObserver = null
let sizeObserver = null

onMounted(() => {
  globalThis.addEventListener?.("message", onMessage)
  globalThis.addEventListener?.("blur", bridge.onWindowBlur)
  globalThis.addEventListener?.("keydown", onKeydown)
  globalThis.document?.addEventListener?.("fullscreenchange", onFullscreenChange)
  if (globalThis.MutationObserver && globalThis.document?.documentElement) {
    themeObserver = new MutationObserver(() => {
      theme.value = readTheme()
      bridge.notify("kt/theme", theme.value)
    })
    themeObserver.observe(globalThis.document.documentElement, { attributes: true, attributeFilter: ["class"] })
  }
  if (globalThis.ResizeObserver && stage.value) {
    sizeObserver = new ResizeObserver(([entry]) => {
      const box = entry?.contentRect
      if (box) stageSize.value = { width: Math.round(box.width), height: Math.round(box.height) }
    })
    sizeObserver.observe(stage.value)
  }
  loadDocument()
})

onBeforeUnmount(() => {
  globalThis.removeEventListener?.("message", onMessage)
  globalThis.removeEventListener?.("blur", bridge.onWindowBlur)
  globalThis.removeEventListener?.("keydown", onKeydown)
  globalThis.document?.removeEventListener?.("fullscreenchange", onFullscreenChange)
  themeObserver?.disconnect()
  sizeObserver?.disconnect()
  if (nativeFull.value) globalThis.document?.exitFullscreen?.().catch?.(() => {})
})

watch(
  () => [spec.value.sha256, spec.value.document_url, spec.value.html, props.html],
  (next, prev) => {
    if (prev && next.some((v, i) => v !== prev[i])) {
      forgetFailures()
      loadDocument()
    }
  },
)

watch(
  () => JSON.stringify(spec.value.data ?? null),
  (next, prev) => {
    if (prev !== undefined && next !== prev) bridge.notify("kt/data", { data: spec.value.data ?? null })
  },
)

watch(
  () => JSON.stringify(props.widget?.state || {}),
  (next, prev) => {
    if (prev !== undefined && next !== prev) bridge.notify("kt/state", { state: props.widget?.state || {} })
  },
)

watch(viewport, (next, prev) => {
  if (JSON.stringify(next) !== JSON.stringify(prev)) bridge.notify("kt/viewport", next)
})

defineExpose({ bridge, enterFullscreen, exitFullscreen, openInTab, reload, pictures: pictures.loaded })
</script>

<style scoped>
.app-frame {
  display: flex;
  flex-direction: column;
  gap: 0.25rem;
  margin: 0.5rem 0;
  background: var(--color-bg, #fff);
}
.app-frame-fill {
  height: 100%;
  margin: 0;
  gap: 0;
}
.app-frame-max {
  position: fixed;
  inset: 0;
  z-index: 3000;
  margin: 0;
  gap: 0;
}
.app-frame-native-full {
  width: 100vw;
  height: 100vh;
  margin: 0;
  gap: 0;
}
.app-frame-bar {
  display: flex;
  align-items: center;
  gap: 0.125rem;
  min-height: 1.75rem;
  padding: 0 0.25rem;
  font-size: var(--kt-fs-caption);
  color: var(--color-text-muted, rgba(120, 120, 120, 0.9));
}
.app-frame-bar-hosted {
  padding-right: 3.75rem;
}
.app-frame-title {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  unicode-bidi: plaintext;
  white-space: nowrap;
  font-weight: 500;
}
.app-frame-btn {
  display: inline-flex;
  align-items: center;
  gap: 0.25rem;
  height: 1.5rem;
  min-width: 1.5rem;
  justify-content: center;
  padding: 0 0.25rem;
  border: 0;
  border-radius: 0.25rem;
  background: transparent;
  color: inherit;
  cursor: pointer;
}
.app-frame-btn:hover:not(:disabled) {
  background: var(--color-card-hover, rgba(160, 160, 160, 0.14));
  color: var(--color-text, inherit);
}
.app-frame-btn:disabled {
  opacity: 0.4;
  cursor: default;
}
.app-frame-stage {
  position: relative;
  display: flex;
  flex-direction: column;
  min-height: 0;
}
.app-frame-fill .app-frame-stage,
.app-frame-max .app-frame-stage,
.app-frame-native-full .app-frame-stage {
  flex: 1;
}
.app-frame-iframe {
  width: 100%;
  border: 1px solid var(--color-border, rgba(160, 160, 160, 0.2));
  border-radius: 0.5rem;
  background: var(--color-bg, #fff);
}
.app-frame-fill .app-frame-iframe,
.app-frame-max .app-frame-iframe,
.app-frame-native-full .app-frame-iframe {
  flex: 1;
  border-radius: 0;
  border: 0;
}
.app-frame-wake {
  padding: 0;
  border: 0;
  background: none;
  color: var(--kg-ink-iolite);
  font: inherit;
  cursor: pointer;
}
.app-frame-wake:hover {
  text-decoration: underline;
}
.app-frame-notice {
  font-size: var(--kt-fs-caption);
  padding: 0.5rem;
}
.app-frame-error {
  container-type: inline-size;
  flex: none;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  padding-right: 0.25rem;
  font-size: var(--kt-fs-caption);
  color: var(--color-text, inherit);
  background: color-mix(in srgb, var(--kg-solid-coral) 14%, var(--color-bg, #fff));
}
.app-frame-error-line {
  flex: 1 1 0;
  min-width: 0;
  display: flex;
  align-items: center;
  gap: 0.5rem;
  min-height: 1.75rem;
  padding: 0.125rem 0.5rem;
  border: 0;
  background: transparent;
  color: inherit;
  text-align: left;
  cursor: pointer;
}
.app-frame-error-icon {
  flex: none;
  color: var(--kg-solid-coral);
}
.app-frame-error-text {
  flex: 0 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  unicode-bidi: plaintext;
  white-space: nowrap;
}
[aria-expanded="true"] > .app-frame-error-text,
.app-frame-error-text.is-whole {
  white-space: normal;
  overflow-wrap: anywhere;
}
.app-frame-error-more {
  flex: none;
  color: var(--color-text-muted, inherit);
}
.app-frame-error-note {
  flex: none;
  margin-left: auto;
  color: var(--color-text-muted, inherit);
}
@container (max-width: 34rem) {
  .app-frame-error-note {
    display: none;
  }
}
.app-frame-allow {
  display: flex;
  flex: none;
  gap: 1rem;
  padding: 0 0.625rem;
}
.app-frame-allow > button {
  padding: 0.125rem 0;
  border: 0;
  background: none;
  color: var(--kg-ink-iolite);
  font: inherit;
  font-weight: 600;
  cursor: pointer;
}
.app-frame-allow > button:hover {
  text-decoration: underline;
}
@container (max-width: 34rem) {
  .app-frame-allow {
    order: 1;
    flex-basis: 100%;
    gap: 1.5rem;
    padding: 0.125rem 0.5rem 0.5rem 1.75rem;
  }
  .app-frame-error-all {
    order: 2;
  }
}
.app-frame-error-all {
  flex: 0 0 100%;
  max-height: 9rem;
  overflow: auto;
  padding: 0 0.5rem 0.5rem 1.75rem;
  overflow-wrap: anywhere;
}
.app-frame-error-all > :not(:last-child) {
  margin-bottom: 0.25rem;
}
.app-frame-error-all > p {
  margin: 0;
  color: var(--color-text-muted, inherit);
}
.app-frame-source {
  max-height: 70vh;
  overflow: auto;
  margin: 0;
  font-size: var(--kt-fs-caption);
  font-family: var(--font-mono, ui-monospace, monospace);
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
</style>
