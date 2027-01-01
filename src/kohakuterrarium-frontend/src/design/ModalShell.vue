<template>
  <div class="fixed inset-0 z-50 flex items-center justify-center bg-black/40 kt-safe [--kt-safe-pad:1rem]" :style="above" @click.self="$emit('close')">
    <div ref="panelEl" role="dialog" aria-modal="true" :aria-label="title || null" :aria-labelledby="title ? null : titleId" class="bg-warm-50 dark:bg-warm-900 rounded-lg shadow-xl border border-solid border-warm-200 dark:border-warm-700 w-full max-h-[min(90vh,100%)] flex flex-col overflow-hidden" :class="wide ? 'max-w-5xl' : 'max-w-2xl'">
      <header class="flex items-center justify-between px-4 py-3 border-b border-warm-200 dark:border-warm-700">
        <h3 :id="titleId" class="min-w-0 kt-text-body font-medium text-warm-800 dark:text-warm-200">
          <slot name="title">{{ title }}</slot>
        </h3>
        <button class="i-carbon-close w-9 h-9 sm:w-5 sm:h-5 text-warm-400 hover:text-warm-700 flex items-center justify-center rounded sm:rounded-none hover:bg-warm-200/60 dark:hover:bg-warm-800 sm:hover:bg-transparent" :title="t('common.close')" @click="$emit('close')" />
      </header>
      <div class="flex-1 overflow-y-auto p-4">
        <slot />
      </div>
      <footer v-if="$slots.footer" class="px-4 py-3 border-t border-warm-200 dark:border-warm-700">
        <slot name="footer" />
      </footer>
    </div>
  </div>
</template>

<script setup>
import { ref, useId } from "vue"

import { useLayer } from "@/design/dom/useLayer"
import { useAboveSheet } from "@/design/sheet/layerZ"
import { useI18n } from "@/platform/i18n/i18n"
import { useWindowBack } from "@/platform/navigation/windowBack"

/** A dialog in the middle of the page; `title` is its name when the slot of that name holds more than words. `wide`: for long texts. */
defineProps({ title: { type: String, default: "" }, wide: { type: Boolean, default: false } })
const emit = defineEmits(["close"])
const { t } = useI18n()
const titleId = useId()
const panelEl = ref(null)
const above = useAboveSheet()
useLayer(panelEl, { close: () => emit("close") })
useWindowBack(() => emit("close"))
</script>
