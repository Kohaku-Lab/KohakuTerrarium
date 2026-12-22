<template>
  <div class="h-full flex flex-col min-h-0" :class="isCompact ? 'kt-v2-canvas' : ''" data-test="v2-side-canvas">
    <header class="canvas-bar kt-v2-line" :class="{ 'kt-v2-chrome canvas-bar-phone': isCompact }">
      <button v-if="isCompact" type="button" class="canvas-btn" :aria-label="t('pearl.back')" data-test="phone-page-back" @click="ctx.closeSide()"><span class="i-carbon-chevron-left text-xl" /></button>
      <button v-if="active" type="button" class="canvas-title" :title="active.name" :aria-expanded="menu === 'entries'" data-test="canvas-title" @click="toggle('entries')">
        <span v-if="!isCompact" :class="active.icon" class="shrink-0 text-warm-500" />
        <span class="canvas-title-text"
          ><b>{{ active.name }}</b
          ><small v-if="isCompact && version">{{ t(`pearl.kind.${active.pearl.kind}`) }} · {{ t("pearl.version", { n: version.number }) }}</small></span
        >
        <span class="i-carbon-chevron-down shrink-0 text-[10px] text-warm-400" />
      </button>
      <span v-else class="canvas-title-text px-2">{{ v2t("side.canvas.title") }}</span>
      <button v-if="version && !isCompact" type="button" class="canvas-version" :class="{ 'canvas-version-old': older }" :aria-expanded="menu === 'versions'" data-test="canvas-versions" @click="toggle('versions')">{{ t("pearl.version", { n: version.number }) }}</button>
      <span class="flex-1" />
      <button v-if="hasSource && !isCompact" type="button" class="canvas-btn" :class="{ 'canvas-btn-on': source }" :title="sourceLabel" :aria-label="sourceLabel" :aria-pressed="source" data-test="canvas-source" @click="toggleSource"><span class="i-carbon-code" /></button>
      <button v-if="actions.length" type="button" class="canvas-btn" :title="t('pearl.more')" :aria-label="t('pearl.more')" :aria-expanded="menu === 'more'" data-test="canvas-more" @click="toggle('more')"><span class="i-carbon-overflow-menu-horizontal" /></button>
      <button v-if="!isCompact" type="button" class="canvas-btn" :title="t('pearl.close')" :aria-label="t('pearl.close')" data-test="v2-side-close" @click="ctx.closeSide()"><span class="i-carbon-close" /></button>
      <template v-if="menu && !isCompact">
        <div class="fixed inset-0 z-20" data-test="canvas-menu-backdrop" @click="menu = ''" />
        <div class="kt-v2-float kt-v2-edge canvas-pop" :class="menu === 'more' ? 'right-2' : 'left-2'"><CanvasLists v-bind="lists" v-on="listEvents" /></div>
      </template>
    </header>
    <PhoneSheet v-if="menu && isCompact" :title="sheetTitle" :close-label="t('pearl.close')" test-id="canvas-sheet" @close="menu = ''"><CanvasLists v-bind="lists" v-on="listEvents" /></PhoneSheet>
    <PearlNotice v-if="older" :version="version" :comparing="comparing" :restorable="canvas.canRestore(active.pearl)" :busy="restoring" @compare="comparing = !comparing" @latest="canvas.select(active.key)" @restore="restore" />

    <div v-if="!active" class="flex-1 flex flex-col items-center justify-center gap-1.5 px-8 text-center" data-test="canvas-empty">
      <span class="i-carbon-application-web mb-1 text-2xl text-warm-400" />
      <b class="text-sm font-medium text-warm-700 dark:text-warm-200">{{ t("pearl.empty") }}</b>
      <span class="text-xs text-warm-500">{{ t("pearl.what") }} {{ t("pearl.emptyHint") }}</span>
    </div>
    <div v-else class="flex-1 min-h-0">
      <PearlViewer v-if="active.pearl" :key="active.key" ref="viewer" :pearl="active.pearl" :version="version" :tab="canvas.tabOf(active.pearl.creature)" :source="source" :compare="comparing && older" />
      <ArtifactViewer v-else :key="active.key" ref="viewer" :artifact="active.local" :source="source" />
    </div>

    <footer v-if="isCompact && version" class="canvas-actions kt-v2-line">
      <button type="button" class="canvas-action" data-test="canvas-versions" @click="toggle('versions')"><span class="i-carbon-time" />{{ t("pearl.versions") }}</button>
    </footer>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from "vue"
import { ElMessage } from "element-plus"

import { pearlFileName } from "@/components/chat/pearls/pearlText"
import { useSessionCanvas } from "@/components/session-v2/model/canvas/sessionCanvas"
import { useSessionV2 } from "@/components/session-v2/model/sessionContext"
import { useV2T } from "@/components/session-v2/model/v2Strings"
import { artifactFileName } from "@/components/session-v2/model/widgets/widgetData"
import PhoneSheet from "@/components/session-v2/phone/PhoneSheet.vue"
import ArtifactViewer from "@/components/session-v2/side/canvas/ArtifactViewer.vue"
import CanvasLists from "@/components/session-v2/side/canvas/CanvasLists.vue"
import PearlNotice from "@/components/session-v2/side/canvas/PearlNotice.vue"
import PearlViewer from "@/components/session-v2/side/canvas/PearlViewer.vue"
import { useBackClose } from "@/composables/useBackClose"
import { useDensity } from "@/composables/useDensity"
import { copyImage, copyText, saveBlob } from "@/utils/clipboardMedia"
import { useI18n } from "@/utils/i18n"
import { pearlsAPI } from "@/utils/pearlsApi"

/**
 * The canvas: one header line (what is open, its version, source, more), the
 * notice above an earlier version, and the open entry at full size. On a phone
 * it is a full page whose lists come up as sheets.
 */
const ctx = useSessionV2()
const canvas = useSessionCanvas()
const { t } = useI18n()
const v2t = useV2T()
const { isCompact } = useDensity()
useBackClose(() => ctx.closeSide(), isCompact)

const viewer = ref(null)
const menu = ref("")
const source = ref(false)
const comparing = ref(false)
const restoring = ref(false)

const active = computed(() => canvas.active.value)
const version = computed(() => canvas.version.value)
const older = computed(() => !!version.value && version.value !== active.value.pearl.latest)
const isPage = computed(() => active.value?.pearl?.kind === "page" || active.value?.local?.type === "html")
const hasSource = computed(() => (isPage.value || active.value?.local?.type === "markdown") && !(comparing.value && older.value))
const sourceLabel = computed(() => t(source.value ? "pearl.preview" : "pearl.source"))

// What is open stays open when a newer pearl arrives above it in the list.
watch(
  () => [canvas.settled.value, active.value?.key],
  ([settled, key]) => {
    if (settled && key && key !== canvas.pearls.activeKey) canvas.select(key)
  },
  { immediate: true },
)
watch(
  () => active.value?.key,
  () => {
    source.value = false
    comparing.value = false
  },
)
watch(older, (now) => {
  if (!now) comparing.value = false
})

const actions = computed(() => {
  const entry = active.value
  if (!entry || entry.local?.type === "widget" || entry.local?.type === "ktui") return []
  const running = isPage.value && !source.value && !comparing.value
  return [isCompact.value && hasSource.value && { id: "source", icon: source.value ? "i-carbon-view" : "i-carbon-code", label: sourceLabel.value }, running && { id: "reload", icon: "i-carbon-renew", label: t("pearl.reload") }, running && { id: "fullscreen", icon: "i-carbon-maximize", label: t("pearl.fullscreen") }, running && { id: "openInTab", icon: "i-carbon-new-tab", label: t("pearl.newTab") }, { id: "download", icon: "i-carbon-download", label: t("pearl.download") }, { id: "copy", icon: "i-carbon-copy", label: t("pearl.copy") }].filter(Boolean)
})
const lists = computed(() => ({ kind: menu.value, entries: canvas.entries.value, active: active.value, version: version.value, actions: actions.value }))
const sheetTitle = computed(() => ({ entries: v2t("side.canvas.title"), versions: t("pearl.versions") })[menu.value] || active.value?.name || "")

const listEvents = {
  entry: (entry) => pick(entry.key),
  version: (item) => pick(active.value.key, item.version_id),
  remove: (entry) => {
    canvas.locals.dismissArtifact(entry.local.id)
    if (!canvas.entries.value.length) menu.value = ""
  },
  action: run,
}

function toggle(name) {
  menu.value = menu.value === name ? "" : name
}

function toggleSource() {
  source.value = !source.value
}

function pick(key, versionId = "") {
  menu.value = ""
  canvas.select(key, versionId)
}

async function run(id) {
  menu.value = ""
  if (id === "source") return toggleSource()
  if (id === "reload" || id === "fullscreen" || id === "openInTab") return viewer.value?.[id]?.()
  if (id === "copy") {
    const copied = await copy().then(
      () => true,
      () => false,
    )
    return copied ? ElMessage.success(t("pearl.copied")) : ElMessage.error(t("pearl.copyFailed"))
  }
  try {
    await download()
  } catch (error) {
    ElMessage.error(t("pearl.loadFailed", { error: error?.message || String(error) }))
  }
}

function pearlBlob() {
  const { scope, pearl_id } = active.value.pearl
  return pearlsAPI.blob(scope, pearl_id, version.value.version_id)
}

async function download() {
  const { pearl, local } = active.value
  if (pearl) return saveBlob(await pearlBlob(), pearlFileName(version.value.title || pearl.title, version.value.media_type))
  const blob = local.type === "image" ? await (await fetch(local.content)).blob() : new Blob([local.content], { type: "text/plain" })
  saveBlob(blob, artifactFileName(local))
}

async function copy() {
  const { pearl, local } = active.value
  if (pearl?.kind === "image") return copyImage(pearlBlob())
  if (pearl) return copyText(await (await pearlBlob()).text())
  if (local.type === "image") return copyImage(fetch(local.content).then((response) => response.blob()))
  return copyText(local.content)
}

async function restore() {
  restoring.value = true
  try {
    await canvas.pearls.restore(active.value.pearl, version.value.version_id)
  } catch (error) {
    ElMessage.error(t("pearl.restoreFailed", { error: error?.response?.data?.detail || error?.message || String(error) }))
  } finally {
    restoring.value = false
  }
}

function onKeydown(event) {
  if (event.key !== "Escape" || !menu.value || isCompact.value) return
  event.stopPropagation()
  menu.value = ""
}
onMounted(() => window.addEventListener("keydown", onKeydown, true))
onBeforeUnmount(() => window.removeEventListener("keydown", onKeydown, true))
</script>

<style scoped>
.canvas-bar {
  position: relative;
  display: flex;
  flex: none;
  align-items: center;
  gap: 0.125rem;
  height: 2.5rem;
  padding: 0 0.5rem;
  border-bottom-width: 1px;
  color: var(--color-text, inherit);
  font-size: 0.8125rem;
}
.canvas-bar-phone {
  height: 3rem;
  padding: 0 0.25rem;
}
.canvas-title {
  display: flex;
  align-items: center;
  gap: 0.375rem;
  min-width: 0;
  height: 1.75rem;
  padding: 0 0.375rem;
  border-radius: 0.375rem;
}
.canvas-bar-phone .canvas-title {
  flex: 0 1 auto;
  height: 2.75rem;
}
.canvas-title-text {
  min-width: 0;
  overflow: hidden;
  line-height: 1.25;
  text-align: left;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.canvas-title-text > * {
  display: block;
  overflow: hidden;
  text-overflow: ellipsis;
}
.canvas-title-text > b {
  font-weight: 500;
}
.canvas-bar-phone .canvas-title-text > b {
  font-size: 0.9375rem;
  font-weight: 600;
}
.canvas-title-text > small {
  color: var(--color-text-muted, #7a7570);
  font-size: 0.75rem;
}
.canvas-title:hover,
.canvas-version:hover,
.canvas-btn:hover {
  background: rgba(140, 130, 120, 0.14);
}
.canvas-version {
  flex: none;
  height: 1.75rem;
  padding: 0 0.5rem;
  border-radius: 0.375rem;
  color: var(--color-text-muted, #7a7570);
  font-size: 0.75rem;
  font-variant-numeric: tabular-nums;
}
.canvas-version-old {
  background: #fbf0d9;
  color: #7a5200;
}
html.dark .canvas-version-old {
  background: #3a2e17;
  color: #f0c878;
}
.canvas-btn {
  display: grid;
  flex: none;
  place-items: center;
  width: 1.75rem;
  height: 1.75rem;
  border-radius: 0.375rem;
  color: var(--color-text-muted, #7a7570);
}
.canvas-bar-phone .canvas-btn {
  width: 2.75rem;
  height: 2.75rem;
}
.canvas-btn-on {
  background: rgba(90, 79, 207, 0.14);
  color: #5a4fcf;
}
html.dark .canvas-btn-on {
  color: #b9aef2;
}
.canvas-pop {
  position: absolute;
  top: calc(100% + 0.25rem);
  z-index: 21;
  width: min(19rem, calc(100% - 1rem));
  max-height: min(26rem, 70vh);
  overflow-y: auto;
  border-width: 1px;
  border-radius: 0.75rem;
  box-shadow: 0 10px 30px rgba(0, 0, 0, 0.18);
}
.canvas-actions {
  display: flex;
  flex: none;
  gap: 0.5rem;
  padding: 0.5rem 0.75rem max(0.5rem, env(safe-area-inset-bottom));
  border-top-width: 1px;
}
.canvas-action {
  display: flex;
  flex: 1;
  align-items: center;
  justify-content: center;
  gap: 0.5rem;
  height: 2.75rem;
  border: 1px solid var(--color-border, rgba(160, 160, 160, 0.3));
  border-radius: 0.75rem;
  color: var(--color-text, inherit);
  font-size: 0.9375rem;
}
</style>
