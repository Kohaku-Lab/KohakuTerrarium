<template>
  <section class="pt-3">
    <h3 class="m-0 px-4 pb-1.5 text-xs font-semibold tracking-[0.05em] text-warm-600 dark:text-warm-400">{{ title }}</h3>
    <div class="flex items-center pr-3">
      <div ref="rowEl" class="flex-1 min-w-0 flex gap-2 overflow-x-auto scrollbar-none pl-4 pr-2" @wheel="wheelAlong">
        <button v-for="chip in chips" :key="chip.key" type="button" class="kt-v2-b h-11 px-3.5 shrink-0 max-w-[62vw] rounded-full border flex items-center gap-1.5 text-[15px] whitespace-nowrap" :class="chip.key === picked ? 'bg-iolite/12 border-iolite/60 text-iolite dark:text-iolite-light font-medium' : 'kt-v2-edge text-warm-700 dark:text-warm-200'" :aria-pressed="chip.key === picked" :disabled="disabled" :data-test="`${testId}-${chip.label}`" @click="$emit('pick', chip)">
          <span :class="chip.icon" class="shrink-0" /><span class="truncate">{{ chip.label }}</span>
        </button>
        <span v-if="!chips.length" class="h-11 flex items-center text-sm text-warm-500">{{ empty }}</span>
      </div>
      <button v-if="more" type="button" class="h-11 px-2 shrink-0 rounded-lg text-sm font-medium whitespace-nowrap text-iolite dark:text-iolite-light" :disabled="disabled" :data-test="`${testId}-more`" @click="$emit('more')">{{ more }}</button>
    </div>
  </section>
</template>

<script setup>
import { nextTick, ref, watch } from "vue"

import { wheelAlong } from "@/design/dom/wheelAlong"

/** One choice as a line of chips that scrolls sideways, `{ key, label, icon }`, and `more` as the way to all of them at its end. */
const props = defineProps({
  title: { type: String, required: true },
  chips: { type: Array, required: true },
  picked: { type: String, default: "" },
  more: { type: String, default: "" },
  empty: { type: String, default: "" },
  disabled: { type: Boolean, default: false },
  testId: { type: String, required: true },
})
defineEmits(["pick", "more"])

const rowEl = ref(null)
watch(
  () => props.picked,
  async () => {
    await nextTick()
    rowEl.value?.querySelector('[aria-pressed="true"]')?.scrollIntoView?.({ block: "nearest", inline: "nearest" })
  },
)
</script>
