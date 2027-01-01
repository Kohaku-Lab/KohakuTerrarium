<template>
  <component :is="isCompact ? AppSheet : ModalShell" v-bind="isCompact ? SHEET : WINDOW" :title="title" @close="$emit('close')">
    <template #title>
      <span class="flex-1 min-w-0 flex items-center gap-2">
        <span class="min-w-0 truncate font-semibold" :class="mono ? 'font-mono' : ''" :title="title">{{ title }}</span>
      </span>
    </template>
    <div ref="textEl" tabindex="-1" class="outline-none">
      <p v-if="failed" class="m-0 py-2 kt-text-body text-coral-shadow dark:text-coral-light" role="alert">
        {{ t("chat.whole.failed") }} <button type="button" class="p-0 border-0 bg-transparent font-inherit text-iolite dark:text-iolite-light cursor-pointer hover:underline" @click="ask">{{ t("common.retry") }}</button>
      </p>
      <p v-if="asking" class="m-0 py-2 kt-text-body text-warm-500" role="status">{{ t("common.loading") }}</p>
      <div v-else class="flex flex-col gap-3 pb-4 kt-conversation-host">
        <WholePart v-for="part in parts(typed)" :key="part.key ?? part.name" v-model:typed="typed" v-bind="part" :name="part.name === title ? '' : part.name" />
      </div>
    </div>
  </component>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref } from "vue"

import ModalShell from "@/design/ModalShell.vue"
import AppSheet from "@/design/sheet/AppSheet.vue"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"
import "@/design/surfaces.css"

import WholePart from "./WholePart.vue"

/**
 * Something of a conversation with all of its texts, nothing cut: `parts(typed)` gives what
 * `WholePart.vue` takes for each. `load` brings first what the page does not have; without it
 * the window shows what there is.
 */
const props = defineProps({
  title: { type: String, default: "" },
  mono: { type: Boolean, default: false },
  parts: { type: Function, required: true },
  load: { type: Function, default: null },
})
const emit = defineEmits(["close"])

const SHEET = { full: true, bodyClass: "px-4 whole-sheet", testId: "whole-window" }
const WINDOW = { wide: true, class: "kt-v2 whole-window", "data-test": "whole-window" }

const { t } = useI18n()
const { isCompact } = useDensity()
const asking = ref(Boolean(props.load))
const failed = ref(false)
const typed = ref(false)
const textEl = ref(null)

/** The key that opened the window closes it, unless a button has the focus; one that is still held down does not. */
function onKey(event) {
  if (event.key === "Enter" && !event.repeat && event.target.contains(textEl.value)) emit("close")
}
onMounted(() => window.addEventListener("keydown", onKey))
onBeforeUnmount(() => window.removeEventListener("keydown", onKey))

async function ask() {
  if (!props.load) return
  asking.value = true
  failed.value = false
  try {
    await props.load()
  } catch {
    failed.value = true
  }
  asking.value = false
}
onMounted(() => {
  ask()
  // The window takes the focus first; on the text the arrow keys scroll it.
  requestAnimationFrame(() => textEl.value?.focus({ preventScroll: true }))
})
</script>

<style>
.whole-window {
  --whole-ground: var(--v2-panel);
  /* The head of a text sticks to the edge of the window, over its padding. */
  --whole-top: -1rem;
}
.whole-sheet {
  --whole-ground: var(--v2-float);
}
</style>
