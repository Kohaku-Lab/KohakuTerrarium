<template>
  <section class="whole-part min-w-0" :aria-label="name || null" data-test="whole-part">
    <header class="sticky z-1 -mx-4 px-4 flex items-center gap-2 min-h-9 [@media(pointer:coarse)]:min-h-11 whole-part__head">
      <h4 class="m-0 min-w-0 truncate kt-text-caption font-semibold text-warm-600 dark:text-warm-300" :class="mono ? 'font-mono' : ''" :title="name">{{ name }}</h4>
      <span v-if="size" class="shrink-0 kt-text-micro text-warm-500">{{ size }}</span>
      <span class="flex-1" />
      <button v-if="hides" type="button" class="whole-key" :aria-pressed="typed" data-test="whole-typed" @click="$emit('update:typed', !typed)"><span :class="typed ? 'i-carbon-view-off' : 'i-carbon-view'" aria-hidden="true" />{{ t(typed ? "chat.whole.hide" : "chat.whole.typed") }}</button>
      <button type="button" class="whole-key" :aria-label="name ? `${t('chat.copy')}: ${name}` : null" data-test="whole-copy" @click="copy(all())"><span :class="copied ? 'i-carbon-checkmark text-aquamarine' : 'i-carbon-copy'" aria-hidden="true" />{{ t(copied ? "chat.copyDone" : "chat.copy") }}</button>
    </header>
    <p v-if="note" class="m-0 pb-2 kt-text-caption text-amber-shadow dark:text-amber-light [overflow-wrap:anywhere] select-text" data-test="whole-note">{{ note }}</p>
    <MarkdownRenderer v-if="rendered" :content="text" class="select-text" />
    <TextBlocks v-else :pieces="pieces" :words="words" class="select-text text-warm-700 dark:text-warm-200" />
    <p v-if="problem" class="m-0 py-2 kt-text-caption text-coral-shadow dark:text-coral-light" role="alert">
      {{ t("chat.whole.failed") }} <button type="button" class="whole-key !inline-flex" @click="readOn">{{ t("common.retry") }}</button>
    </p>
    <p v-else-if="next != null" ref="endEl" class="m-0 py-2 kt-text-caption text-warm-500">{{ t("common.loading") }}</p>
  </section>
</template>

<script setup>
import { computed, onBeforeUnmount, ref, shallowRef, watch } from "vue"

import { formatBytes } from "@/design/format/bytes"
import { useNearView } from "@/design/dom/useNearView"
import MarkdownRenderer from "@/features/markdown/MarkdownRenderer.vue"
import { useCopy } from "@/platform/clipboard/useCopy"
import { useI18n } from "@/platform/i18n/i18n"

import TextBlocks from "./TextBlocks.vue"

/** One text of the window, whole, with its copy button. With `read` it is a file that comes in pieces. */
const props = defineProps({
  name: { type: String, default: "" },
  text: { type: String, default: "" },
  note: { type: String, default: "" },
  words: { type: Boolean, default: false },
  mono: { type: Boolean, default: false },
  hides: { type: Boolean, default: false },
  typed: { type: Boolean, default: false },
  // `(at) => Promise<{text, next, size}>`
  read: { type: Function, default: null },
})
defineEmits(["update:typed"])

// Longer sentences are shown as they were written: drawing them would take long.
const MOST_DRAWN = 100000
// A file up to this size comes whole by itself; of a larger one what the reader comes to.
const COMES_WHOLE = 16 * 1024 * 1024
const SAYS_SIZE = 2000

const { t } = useI18n()
const { copied, copy } = useCopy()

const came = shallowRef([])
const next = ref(props.read ? 0 : null)
const bytes = ref(0)
const problem = ref(false)
const pieces = computed(() => (props.read ? came.value : [props.text]))
const rendered = computed(() => props.words && !props.read && props.text.length <= MOST_DRAWN)
const size = computed(() => {
  const of = props.read ? bytes.value : props.text.length
  return of > SAYS_SIZE ? formatBytes(of) : ""
})

const scrollerOf = (el) => {
  while ((el = el?.parentElement)) if (/auto|scroll/.test(getComputedStyle(el).overflowY)) return el
  return null
}

let reading = null
let gone = false
onBeforeUnmount(() => (gone = true))

async function take() {
  let piece = null
  try {
    piece = await props.read(next.value)
  } catch {
    problem.value = true
  }
  reading = null
  if (!piece) return
  came.value = [...came.value, piece.text]
  bytes.value = piece.size
  next.value = piece.next ?? null
}

/** The next piece of the file; one reading at a time. */
function readOn() {
  problem.value = false
  return (reading ||= take())
}

const endEl = ref(null)
const scroller = computed(() => scrollerOf(endEl.value))
const near = useNearView(endEl, scroller, { margin: 2000 })
watch(
  [next, near, problem],
  async () => {
    if (next.value == null || gone || problem.value || reading) return
    if (next.value && bytes.value > COMES_WHOLE && !near.value) return
    await new Promise(requestAnimationFrame)
    if (!gone) void readOn()
  },
  { immediate: true, flush: "post" },
)

/** The whole text, also what has not come yet. */
function all() {
  if (next.value == null) return pieces.value.join("")
  return (async () => {
    while (next.value != null) {
      await readOn()
      if (problem.value) throw new Error("the rest did not come")
    }
    return pieces.value.join("")
  })()
}
</script>

<style scoped>
.whole-part__head {
  top: var(--whole-top, 0);
  background: var(--whole-ground);
}
.whole-key {
  flex: none;
  display: flex;
  align-items: center;
  gap: 0.3125rem;
  min-height: 1.75rem;
  padding: 0 0.5rem;
  border: 0;
  border-radius: 0.375rem;
  background: none;
  color: var(--kg-ink-iolite);
  font: inherit;
  font-size: var(--kt-fs-caption);
  cursor: pointer;
}
.whole-key:hover {
  background: var(--kg-wash-iolite);
}
@media (pointer: coarse) {
  .whole-key {
    min-height: 2.75rem;
  }
}
</style>
