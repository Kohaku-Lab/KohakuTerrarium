<template>
  <!--
    InlineUiBlock: one <ui> block from an assistant reply, drawn with the kt.ui tree. What
    cannot be drawn stands as words or as a small note in its place; only a block that holds
    nothing at all shows its source instead.
  -->
  <div class="kt-inline-ui" :class="{ 'kt-inline-ui-page': page, 'kt-inline-ui-fill': fill }" data-test="inline-ui">
    <MarkdownRenderer v-if="broken" :content="spokenWords(good?.root, scope)" :breaks="true" data-test="inline-ui-words" />
    <details v-else-if="empty" class="kt-inline-ui-empty" data-test="inline-ui-error">
      <summary class="kt-text-micro text-warm-400 cursor-pointer">{{ t("chat.inlineUi.failed") }}</summary>
      <pre class="ktui-code"><code>{{ source }}</code></pre>
    </details>
    <template v-else-if="good">
      <div v-if="page && canOpenCanvas" class="kt-inline-ui-actions">
        <el-button size="small" link type="primary" data-test="inline-ui-open-canvas" @click="openCanvas">{{ t("chat.openInCanvas") }}</el-button>
      </div>
      <UiTree :widget="widget" :host="host" />
      <div v-if="incomplete" class="kt-text-micro text-amber px-1" data-test="inline-ui-incomplete">{{ t("chat.inlineUi.incomplete") }}</div>
    </template>
    <div v-else class="kt-text-micro text-warm-400 px-1" data-test="inline-ui-pending">{{ t("chat.inlineUi.building") }}</div>
  </div>
</template>

<script setup>
import { computed, onErrorCaptured, ref, shallowRef, watch } from "vue"
import { ElButton } from "element-plus"

import MarkdownRenderer from "@/features/markdown/MarkdownRenderer.vue"
import { readMarkup } from "./markup/index.js"
import UiTree from "./elements/UiTree.vue"
import { repairSpec } from "./check/repair.js"
import { spokenWords } from "./live/spoken.js"
import { useSharedT } from "@/platform/i18n/sharedT"
import { buildScope } from "./live/runtime.js"
import { shareSpec } from "./check/shareSpec.js"

const t = useSharedT()

const props = defineProps({
  source: { type: String, required: true },
  closed: { type: Boolean, default: true },
  streaming: { type: Boolean, default: false },
  canOpenCanvas: { type: Boolean, default: false },
  fill: { type: Boolean, default: false },
  // ``{key, state, set(patch), claim()}`` from AssistantText; null keeps state local.
  binding: { type: Object, default: null },
  sayBlocked: { type: String, default: "" },
})

const emit = defineEmits(["say", "open-canvas"])

const good = shallowRef(null)
const cut = ref(false)
const empty = ref(false)
const broken = ref(false)

const final = computed(() => props.closed || !props.streaming)
// The reply ended inside a part of the block.
const incomplete = computed(() => !props.closed && final.value && cut.value)
const page = computed(() => good.value?.layout === "page")
const scope = computed(() => buildScope(good.value, props.binding?.state))

watch(
  () => [props.source, final.value],
  () => {
    const read = readMarkup(props.source, { streaming: !final.value })
    const { spec, fatal } = repairSpec(read.spec)
    cut.value = read.cut
    empty.value = final.value && fatal.length > 0
    broken.value = false
    if (!fatal.length) good.value = shareSpec(good.value, spec)
  },
  { immediate: true },
)

const widget = computed(() => ({ id: "", spec: good.value || {}, state: props.binding?.state || {}, closed: false, streaming: !final.value }))
const host = {
  send() {},
  setState: (patch) => props.binding?.set(patch),
  say: (text) => emit("say", text),
  get sayBlocked() {
    return props.sayBlocked
  },
}

watch(
  () => props.binding?.key,
  () => props.binding?.claim(),
  { immediate: true },
)

function openCanvas() {
  emit("open-canvas", { source: props.source, title: good.value?.title || "" })
}

onErrorCaptured(() => {
  broken.value = true
  return false
})
</script>

<style scoped>
.kt-inline-ui {
  margin: 0.5rem 0;
}
.kt-inline-ui-page {
  width: 100%;
}
.kt-inline-ui-fill {
  height: 100%;
  margin: 0;
  overflow: auto;
}
.kt-inline-ui-actions {
  display: flex;
  justify-content: flex-end;
}
</style>
