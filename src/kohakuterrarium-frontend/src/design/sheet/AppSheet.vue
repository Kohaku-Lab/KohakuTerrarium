<template>
  <Teleport to="body">
    <div v-show="!covered" class="kt-v2 kt-sheet fixed inset-0 z-[2000] flex flex-col justify-end" role="dialog" aria-modal="true" :aria-label="title" :style="z ? { zIndex: z } : null" :data-test="testId" @click.capture="onClick">
      <div class="absolute inset-0 bg-black/45" data-test="sheet-backdrop" @click="$emit('close')" />
      <section class="kt-tap kt-v2-float kt-sheet-card relative w-full rounded-t-2xl shadow-2xl flex flex-col min-h-0" :class="{ 'kt-sheet-card--full': full, 'kt-sheet-card--held': drag.dragging.value }" :style="drag.offset.value ? { transform: `translateY(${drag.offset.value}px)` } : null" data-test="sheet-card">
        <div class="shrink-0 touch-none" data-test="sheet-handle" @pointerdown="drag.start" @pointermove="drag.move" @pointerup="drag.end" @pointercancel="drag.end">
          <div class="kt-sheet-grip flex justify-center pt-2"><span class="w-10 h-1 rounded-full bg-warm-300 dark:bg-warm-600" /></div>
          <header class="kt-v2-line min-h-12 flex items-center gap-2 pr-1 border-b" :class="nested ? 'pl-1' : 'pl-4'">
            <button v-if="nested" type="button" :class="BUTTON" :aria-label="t('common.back')" data-test="sheet-back" @click="$emit('back')"><span class="i-carbon-chevron-left kt-text-h2" /></button>
            <slot name="title">
              <h2 class="flex-1 min-w-0 truncate kt-text-emphasis font-semibold text-warm-800 dark:text-warm-100">{{ title }}</h2>
            </slot>
            <slot name="actions" />
            <button type="button" :class="BUTTON" :aria-label="closeLabel || t('common.close')" data-test="sheet-close" @click="$emit('close')"><span class="i-carbon-close kt-text-title" /></button>
          </header>
        </div>
        <div class="flex-1 min-h-0 overflow-x-hidden overflow-y-auto overscroll-contain" :class="bodyClass"><slot /></div>
        <footer v-if="$slots.footer" class="kt-v2-line shrink-0 border-t px-4 pt-3 pb-[max(0.75rem,env(safe-area-inset-bottom))]"><slot name="footer" /></footer>
        <div v-else class="shrink-0 h-[env(safe-area-inset-bottom)]" />
      </section>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, inject, onBeforeUnmount, onMounted } from "vue"

import { LAYER_COVERED, LAYER_Z } from "@/design/sheet/layerZ"
import { useSheetDrag } from "@/design/sheet/useSheetDrag"
import { useBackClose } from "@/platform/navigation/useBackClose"
import { useOpeningTap } from "@/platform/navigation/useOpeningTap"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * The sheet of the touch screens: a title bar with close, a scrolling body and
 * an optional footer, as high as its content or, with `full`, nearly the whole
 * screen. The close button, the backdrop, pulling it down, Esc and the
 * browser's Back emit `close`. A sheet opened from another one has a `depth`
 * above 1: it shows a back arrow, and that and Back emit `back` instead.
 */
const props = defineProps({
  title: { type: String, default: "" },
  closeLabel: { type: String, default: "" },
  full: { type: Boolean, default: false },
  depth: { type: Number, default: 1 },
  bodyClass: { type: String, default: "" },
  testId: { type: String, default: "sheet" },
})
const emit = defineEmits(["close", "back"])

const BUTTON = "w-11 h-11 shrink-0 flex items-center justify-center rounded-full text-warm-500 active:bg-warm-200/60 dark:active:bg-warm-800"

const { t } = useI18n()
const z = inject(LAYER_Z, null)
const covered = inject(LAYER_COVERED, false)
const onClick = useOpeningTap()
const nested = computed(() => props.depth > 1)
const drag = useSheetDrag(() => emit("close"))
useBackClose(
  () => emit(nested.value ? "back" : "close"),
  true,
  () => props.depth,
)

function onKeydown(e) {
  if (e.key !== "Escape") return
  e.stopPropagation()
  emit("close")
}
onMounted(() => window.addEventListener("keydown", onKeydown, true))
onBeforeUnmount(() => window.removeEventListener("keydown", onKeydown, true))
</script>

<style scoped>
.kt-sheet {
  bottom: var(--kt-keyboard, 0px);
  padding-top: env(safe-area-inset-top);
}
.kt-sheet-card {
  padding-inline: env(safe-area-inset-left) env(safe-area-inset-right);
  max-height: 85%;
  transition: transform 160ms ease-out;
}
.kt-sheet-card--full {
  height: 92%;
  max-height: none;
}
.kt-sheet-card--held {
  transition: none;
}
@media (min-width: 700px) and (min-height: 481px) {
  .kt-sheet {
    align-items: center;
    justify-content: center;
  }
  .kt-sheet-card {
    max-width: 35rem;
    /* What is left above a keyboard is low: nearly all of it. */
    max-height: max(85%, min(100% - 1rem, 30rem));
    border-radius: 1rem;
    overflow: hidden;
  }
  .kt-sheet-card--full {
    height: max(80%, min(100% - 1rem, 30rem));
    max-height: none;
  }
  .kt-sheet-grip {
    visibility: hidden;
  }
}
@media (max-height: 480px) {
  .kt-sheet-card {
    max-height: 100%;
  }
  .kt-sheet-card--full {
    height: 100%;
  }
}
@media (prefers-reduced-motion: reduce) {
  .kt-sheet-card {
    transition: none;
  }
}
</style>
