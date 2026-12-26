<template>
  <div ref="root" class="h-full min-h-0 flex flex-col" data-test="pearl-viewer">
    <div v-if="error" class="flex-1 flex items-center justify-center px-6 text-center kt-text-caption text-coral" role="alert" data-test="pearl-error">{{ t("pearl.loadFailed", { error }) }}</div>
    <div v-else-if="!shown" class="flex-1 flex items-center justify-center kt-text-caption text-warm-400">{{ t("pearl.loading") }}</div>
    <PictureView v-else-if="pearl.kind === 'image' && !shown.other" :src="shown.detail.url" :name="pearl.title" :drawing="isDrawing" data-test="pearl-image" />
    <div v-else-if="PICTURES.includes(pearl.kind)" class="flex-1 min-h-0 overflow-auto p-4 bg-warm-100 dark:bg-warm-950" :class="shown.other ? 'grid gap-4 content-start grid-cols-[repeat(auto-fit,minmax(14rem,1fr))]' : 'flex'">
      <figure v-for="side in sides" :key="side.number" class="min-w-0" :class="shown.other ? '' : 'm-auto max-h-full flex'">
        <figcaption v-if="shown.other" class="pb-1 kt-text-caption text-warm-500">{{ t("pearl.version", { n: side.number }) }}</figcaption>
        <video v-if="pearl.kind === 'video'" :src="side.detail.url" controls playsinline class="max-w-full rounded shadow-sm" :class="shown.other ? '' : 'max-h-full'" data-test="pearl-video" />
        <button v-else type="button" class="block p-0 border-0 bg-transparent cursor-zoom-in" :title="t('picture.larger')" @click="openImageLightbox(side.detail.url, { name: pearl.title, drawing: isDrawing })"><img :src="side.detail.url" :alt="pearl.title" class="max-w-full rounded shadow-sm" :class="isDrawing ? 'w-160' : ''" data-test="pearl-image" /></button>
      </figure>
    </div>
    <div v-else-if="shown.other && pearl.kind === 'page' && !source" class="pearl-sides" data-test="pearl-sides">
      <figure v-for="side in sides" :key="side.id">
        <figcaption>{{ t("pearl.version", { n: side.number }) }}</figcaption>
        <AppFrame class="flex-1 min-h-0" :widget="widgetOf(side.detail)" :html="side.detail.html" :allowed-hosts="side.detail.allowed_hosts" bridge :bar="false" fill />
      </figure>
    </div>
    <DiffView v-else-if="shown.other" class="flex-1 min-h-0" :text-size="textSize('canvas')" :original="diff.original" :modified="diff.modified" :language="diff.language" wrap fold :overview="false" />
    <div v-else-if="source || pearl.kind === 'code'" class="flex-1 min-h-0"><CodeFileView :style="textZoom('canvas')" :text="textOf(shown.detail)" :language="pearlLanguage(pearl)" :wrap="isCompact || pearl.kind === 'doc'" :picking="pointing" @pick="$emit('pointed', linesPlace(textOf(shown.detail), $event))" /></div>
    <div v-else-if="pearl.kind === 'doc'" class="flex-1 min-h-0 overflow-auto" :style="textZoom('canvas')" data-test="pearl-doc">
      <div class="pearl-doc md-document max-w-3xl mx-auto px-5 py-4 kt-text-emphasis text-warm-800 dark:text-warm-200"><MarkdownRenderer :content="shown.detail.text" :can-pin="false" /></div>
    </div>
    <AppFrame v-else :key="live ? 'live' : shown.version.version_id" ref="frame" class="flex-1 min-h-0" :widget="widget" :host="live ? host : null" :html="shown.detail.html" :allowed-hosts="shown.detail.allowed_hosts" bridge :bar="false" fill pointable :pointing="pointing" @pointed="onPlace" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref, shallowRef, watch } from "vue"

import MarkdownRenderer from "@/features/markdown/MarkdownRenderer.vue"
import { pearlLanguage } from "@/features/canvas/cards/pearlText"
import { linesPlace, readPlace } from "@/features/files/reference/pointing"
import AppFrame from "@/features/pageFrame/AppFrame.vue"
import { placePointer } from "@/features/pageFrame/placePointer"
import { useSessionCanvas } from "@/features/session/model/canvas/sessionCanvas"
import CodeFileView from "@/features/files/CodeFileView.vue"
import PictureView from "@/features/pictures/PictureView.vue"
import DiffView from "@/features/session/workspace/DiffView.vue"
import { ownPx } from "@/platform/device/pageZoom"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"
import { openImageLightbox } from "@/platform/links/imageLightbox"
import { pearlsAPI } from "@/features/canvas/store/pearlsApi"
import { textSize, textZoom } from "@/platform/textSize/sizes"

/**
 * One version of a pearl at full size. The latest page is connected to its
 * creature, which is told what fails in it; an earlier one runs on its own, so
 * using it changes nothing.
 * `compare` shows the version beside the latest one: pictures and pages side by
 * side, each page on its own, and the differences of a text or `source`. While `pointing`, the user
 * chooses a place in it, and `pointed` brings it, or null when they gave up.
 */
const props = defineProps({
  pearl: { type: Object, required: true },
  version: { type: Object, required: true },
  source: { type: Boolean, default: false },
  compare: { type: Boolean, default: false },
  pointing: { type: Boolean, default: false },
})
const emit = defineEmits(["pointed"])

const PICTURES = ["image", "video"]

const canvas = useSessionCanvas()
const { isCompact } = useDensity()
const { t } = useI18n()
const frame = ref(null)
const failed = ref("")
const away = computed(() => canvas.awayFrom(props.pearl))
const error = computed(() => failed.value && (away.value ? t("machine.away", { machine: away.value }) : failed.value))
// The links and pictures of a document lead to the files its creature sees.
canvas.provideFiles(() => props.pearl)
const textOf = (detail) => detail.text ?? detail.html
// {version, detail, other}: what is on screen, kept until its successor is loaded.
const shown = shallowRef(null)
let request = 0

// An SVG has no size of its own to speak of: it is shown as large as there is room.
const isDrawing = computed(() => shown.value.version.media_type === "image/svg+xml")
const live = computed(() => shown.value.version.version_id === props.pearl.latest.version_id)
const pageErrors = canvas.errorsOf(props.pearl, () => (live.value ? shown.value.version.version_id : ""))
const host = canvas.pageHost(props.pearl, { pageErrors })
const widgetOf = ({ title, data, allowed_hosts, state }) => ({ id: props.pearl.pearl_id, title, surface: "canvas", spec: { data, allowed_hosts }, state: state || {}, awaiting: false })
const widget = computed(() => {
  const now = live.value ? canvas.pageState(props.pearl) : null
  const own = widgetOf(shown.value.detail)
  return { ...own, state: now?.state || own.state, awaiting: !!now?.awaiting }
})
function load(version) {
  const { scope, pearl_id, kind } = props.pearl
  return PICTURES.includes(kind) ? pearlsAPI.image(scope, pearl_id, version.version_id).then((url) => ({ url })) : pearlsAPI.version(scope, pearl_id, version.version_id)
}

function release(value) {
  for (const detail of [value?.detail, value?.other]) if (detail?.url?.startsWith("blob:")) URL.revokeObjectURL(detail.url)
}

const against = () => (props.compare ? props.pearl.latest.version_id : "")
async function show() {
  const mine = ++request
  const { version } = props
  failed.value = ""
  try {
    const [detail, other] = await Promise.all([load(version), against() ? load(props.pearl.latest) : null])
    const next = { version, detail, other }
    if (mine !== request) return release(next)
    release(shown.value)
    shown.value = next
  } catch (err) {
    if (mine === request) failed.value = err?.response?.data?.detail || err?.message || String(err)
  }
}
// A list read again brings the same versions: only one that failed is loaded anew.
watch([() => props.version.version_id, against], show, { immediate: true })
watch([away, () => props.version], () => !away.value && failed.value && show())
onBeforeUnmount(() => {
  request++
  release(shown.value)
})

const sides = computed(() => {
  const { version, detail, other } = shown.value
  const { version_id: id, number } = props.pearl.latest
  return [{ id: version.version_id, number: version.number, detail }, ...(other ? [{ id, number, detail: other }] : [])]
})
// Two versions of one page can differ in their data alone.
const diff = computed(() => {
  const { detail, other } = shown.value
  if (textOf(detail) !== textOf(other)) return { original: textOf(detail), modified: textOf(other), language: pearlLanguage(props.pearl) }
  const text = (data) => JSON.stringify(data ?? null, null, 2)
  return { original: text(detail.data), modified: text(other.data), language: "json" }
})

// A document or picture is part of this page, so the pointer works here; a page has its own.
const TAKES = { doc: "h1,h2,h3,h4,h5,h6,p,li,dt,dd,td,th,pre,blockquote,img", image: "img" }
const root = ref(null)
let pointer = null
// The one picture of an image needs no name of its own.
const onPlace = (raw) => emit("pointed", readPlace(raw && props.pearl.kind === "image" ? { box: raw.box, of: raw.of } : raw))
onMounted(() => {
  const blocks = TAKES[props.pearl.kind]
  if (blocks) pointer = placePointer(root.value, { blocks, own: ownPx, onPlace, onCancel: () => emit("pointed", null) })
})
watch(
  () => props.pointing && !(props.source && props.pearl.kind === "doc"),
  (on) => pointer?.set(on),
)
onBeforeUnmount(() => pointer?.destroy())

defineExpose({
  reload: () => frame.value?.reload(),
  openInTab: () => (frame.value ? frame.value.openInTab() : globalThis.open?.(shown.value?.detail.url, "_blank", "noopener")),
  /** The pictures of the folder that the running page shows, by path. */
  pictures: () => frame.value?.pictures || {},
  fullscreen: () => frame.value?.enterFullscreen(),
})
</script>

<style scoped>
/* Two columns, or one above the other where a page would get too narrow. */
.pearl-sides {
  display: grid;
  flex: 1;
  grid-auto-rows: minmax(0, 1fr);
  grid-template-columns: repeat(auto-fit, minmax(min(17rem, 100%), 1fr));
  gap: 1px;
  min-height: 0;
  background: var(--color-border);
}
.pearl-sides > figure {
  display: flex;
  flex-direction: column;
  min-width: 0;
  min-height: 0;
  margin: 0;
  background: var(--color-bg);
}
.pearl-sides figcaption {
  flex: none;
  padding: 0.25rem 0.75rem;
  color: var(--color-text-muted);
  font-size: var(--kt-fs-caption);
}
.pearl-doc :deep(.md-content > :first-child) {
  margin-top: 0;
}
</style>
