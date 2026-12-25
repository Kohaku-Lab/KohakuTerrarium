<template>
  <div ref="el" class="pearl-look" inert aria-hidden="true">
    <span class="pearl-look-icon" :class="pearlIcon(pearl.kind)" />
    <img v-if="pearl.kind === 'image' && !broken" class="kt-see-through" :src="smallPicture(pearl)" loading="lazy" alt="" :style="{ '--ratio': ratio }" @load="ratio = $event.target.naturalWidth / $event.target.naturalHeight || 1" @error="broken = true" />
    <video v-else-if="pearl.kind === 'video'" v-show="near && !broken" :src="near ? `${savedPicture(pearl)}#t=0.1` : undefined" preload="metadata" muted playsinline @error="broken = near" />
    <div v-else-if="detail && size.width" class="pearl-look-sheet" :class="{ 'pearl-look-code': pearl.kind === 'code' }" :style="sheet">
      <PageLook v-if="pearl.kind === 'page'" :pearl-id="pearl.pearl_id" :detail="detail" :width="drawnWidth" :height="drawnHeight" />
      <MarkdownRenderer v-else-if="pearl.kind === 'doc'" class="md-document kt-text-emphasis" :content="beginningOf(detail.text || '')" :can-pin="false" />
      <!-- eslint-disable-next-line vue/no-v-html -->
      <pre v-else class="hljs" v-html="code" />
    </div>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, reactive, ref, shallowRef, watch } from "vue"

import { useNearView } from "@/design/dom/useNearView"
import { pearlIcon, pearlLanguage } from "@/features/canvas/cards/pearlText"
import PageLook from "@/features/canvas/look/PageLook.vue"
import { beginningOf, versionOf } from "@/features/canvas/look/looks"
import { savedPicture, smallPicture } from "@/features/canvas/store/pearlsApi"
import { codeLanguages, highlightCode } from "@/features/chat/markdown/codeHighlight"
import MarkdownRenderer from "@/features/chat/markdown/MarkdownRenderer.vue"
import { provideFileMedia } from "@/features/session/model/files/workspaceMedia"

/**
 * What a listed pearl looks like, small: its page, document, code or picture as the canvas
 * draws it. It is there while it is near what `scroller` shows, and an icon until it is
 * drawn or when it cannot be read. `files` is the `{session, creature}` whose files it may
 * show: where it runs now, or a copy that brought them along.
 */
const props = defineProps({
  pearl: { type: Object, required: true },
  scroller: { type: Object, default: null },
  files: { type: Object, default: null },
})

// So wide is what is drawn: like the canvas beside a chat, or a phone for a narrow card.
const WIDE = 640
const NARROW = 420
const NARROW_CARD = 210
const CODE_LINES = 40
// A card that only passes by is not read.
const PASSING_MS = 150

const el = ref(null)
const near = useNearView(
  el,
  computed(() => props.scroller),
  { margin: 300 },
)
const size = reactive({ width: 0, height: 0 })
const detail = shallowRef(null)
const broken = ref(false)
// Width by height of a picture, which stands whole in the card.
const ratio = ref(1.6)
provideFileMedia(() => props.files)

const drawnWidth = computed(() => (size.width < NARROW_CARD ? NARROW : WIDE))
const scale = computed(() => size.width / drawnWidth.value)
const drawnHeight = computed(() => Math.ceil(size.height / scale.value))
const sheet = computed(() => ({ width: `${drawnWidth.value}px`, height: `${drawnHeight.value}px`, transform: `scale(${scale.value})` }))
const code = computed(() => {
  const text = (detail.value.text || "").split("\n").slice(0, CODE_LINES).join("\n")
  void codeLanguages.value
  return highlightCode(text, pearlLanguage(props.pearl)) ?? text.replace(/&/g, "&amp;").replace(/</g, "&lt;")
})

let timer = null
async function load() {
  const { pearl } = props
  const found = await versionOf(pearl).catch(() => null)
  if (near.value && pearl === props.pearl) detail.value = found
}
watch(
  [near, () => props.pearl],
  ([isNear]) => {
    clearTimeout(timer)
    if (["image", "video"].includes(props.pearl.kind)) return
    if (isNear) timer = setTimeout(load, detail.value ? 0 : PASSING_MS)
    else detail.value = null
  },
  { immediate: true },
)

let observer = null
onMounted(() => {
  const measure = () => Object.assign(size, { width: el.value.clientWidth, height: el.value.clientHeight })
  measure()
  if (!globalThis.ResizeObserver) return
  observer = new ResizeObserver(measure)
  observer.observe(el.value)
})
onBeforeUnmount(() => {
  observer?.disconnect()
  clearTimeout(timer)
})
</script>

<style scoped>
.pearl-look {
  position: relative;
  aspect-ratio: 16 / 10;
  overflow: hidden;
  background: var(--color-bg);
  pointer-events: none;
}
.pearl-look-icon {
  position: absolute;
  inset: 0;
  margin: auto;
  color: var(--color-text-faint);
  font-size: 1.75rem;
}
.pearl-look {
  container-type: size;
}
.pearl-look > :is(img, video) {
  position: absolute;
  inset: 0;
  margin: auto;
  width: 100%;
  height: 100%;
  object-fit: contain;
}
.pearl-look > img {
  width: min(100cqw, 100cqh * var(--ratio));
  height: auto;
}
.pearl-look > video {
  background: var(--color-bg);
}
.pearl-look-sheet {
  position: absolute;
  top: 0;
  left: 0;
  overflow: hidden;
  transform-origin: 0 0;
}
.pearl-look-sheet > .md-document,
.pearl-look-code > pre {
  height: 100%;
  margin: 0;
  overflow: hidden;
  background: var(--color-surface);
}
.pearl-look-sheet > .md-document {
  padding: 1.25rem 1.75rem;
  color: var(--color-text);
}
.pearl-look-code > pre {
  padding: 1rem 1.25rem;
  font-family: var(--font-mono, monospace);
  font-size: var(--kt-fs-emphasis);
  line-height: 1.55;
  tab-size: 4;
  white-space: pre;
}
</style>
