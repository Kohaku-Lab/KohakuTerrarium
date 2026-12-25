<template>
  <div ref="root" class="h-full min-h-0 flex flex-col bg-warm-100 dark:bg-warm-950" data-test="picture-view">
    <div ref="stage" class="flex-1 min-h-0 overflow-auto overscroll-contain flex p-3 outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-iolite/50" tabindex="0" role="group" :aria-label="name || t('picture.view')" data-test="picture-stage">
      <div ref="frame" class="relative m-auto shrink-0 select-none" :class="own.width ? '' : 'max-w-full max-h-full'">
        <img v-bind="$attrs" :src="wholePicture(src)" :alt="name" class="kt-see-through block w-full h-auto rounded shadow-sm" :class="shown.fits ? (markable ? '' : 'cursor-zoom-in') : ''" draggable="false" @load="measure" />
        <slot />
      </div>
    </div>
    <div v-if="shown.percent" class="shrink-0 h-9 [@media(pointer:coarse)]:h-13 flex items-center justify-center gap-0.5 kt-text-caption text-warm-600 dark:text-warm-300" role="toolbar" :aria-label="t('picture.size')" data-test="picture-bar">
      <button type="button" class="kt-picture-btn" :disabled="shown.fits" :title="t('picture.smaller')" :aria-label="t('picture.smaller')" data-test="picture-smaller" @click="zoom.smaller()"><span class="i-carbon-subtract" /></button>
      <span class="min-w-11 text-center tabular-nums" data-test="picture-percent">{{ shown.percent }} %</span>
      <button type="button" class="kt-picture-btn" :title="t('picture.larger')" :aria-label="t('picture.larger')" data-test="picture-larger" @click="zoom.larger()"><span class="i-carbon-add" /></button>
      <button type="button" class="kt-picture-btn ml-1.5" :aria-pressed="shown.fits" :class="shown.fits ? 'is-on' : ''" data-test="picture-fit" @click="zoom.fit()">{{ t("picture.fit") }}</button>
      <button type="button" class="kt-picture-btn" :aria-pressed="shown.isOriginal" :class="shown.isOriginal ? 'is-on' : ''" data-test="picture-original" @click="zoom.original()">{{ t("picture.original") }}</button>
    </div>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, reactive, ref, watch } from "vue"

import { useI18n } from "@/platform/i18n/i18n"
import { wholePicture } from "@/platform/links/smallPicture"
import { ownSizeOf, pictureZoom } from "@/platform/pictures/pictureZoom"

/**
 * One picture as large as there is room, and larger by wheel, pinch, click or key
 * (`platform/pictures/pictureZoom.js`). A `drawing` has no size of its own to speak of and is
 * shown large. What the slot holds lies over the picture and grows with it. While `markable`
 * a drag and a click are left to the slot's owner. Another picture of the same size keeps the place;
 * attributes go to the `<img>`.
 */
defineOptions({ inheritAttrs: false })
const props = defineProps({
  src: { type: String, default: "" },
  name: { type: String, default: "" },
  drawing: { type: Boolean, default: false },
  markable: { type: Boolean, default: false },
})

const { t } = useI18n()
const root = ref(null)
const stage = ref(null)
const frame = ref(null)
const own = reactive({ width: 0, height: 0 })
const shown = ref({ percent: 0, fits: true, isOriginal: false, larger: false })
let zoom = null

function measure({ target }) {
  const { width, height } = ownSizeOf(target, props.drawing)
  const isSame = own.width === width && own.height === height
  Object.assign(own, { width, height })
  if (isSame) zoom.refresh()
  else zoom.fit()
}

onMounted(() => {
  zoom = pictureZoom(stage.value, frame.value, {
    ownSize: () => own,
    isMarked: () => props.markable,
    hasPoints: () => !props.drawing,
    keys: root.value,
    onChange: (now) => (shown.value = now),
  })
})
watch(
  () => props.markable,
  () => zoom.refresh(),
)
onBeforeUnmount(() => zoom?.destroy())

defineExpose({ frame, shown })
</script>

<style scoped>
.kt-picture-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 1.75rem;
  height: 1.625rem;
  padding: 0 0.5rem;
  border: 0;
  border-radius: 0.375rem;
  background: transparent;
  color: inherit;
  cursor: pointer;
}
.kt-picture-btn:hover:not(:disabled) {
  background: rgb(120 110 98 / 0.14);
}
.kt-picture-btn:disabled {
  opacity: 0.4;
  cursor: default;
}
.kt-picture-btn.is-on {
  background: rgb(120 110 98 / 0.24);
  color: var(--color-text);
  font-weight: 500;
}
@media (pointer: coarse) {
  .kt-picture-btn {
    height: 2.75rem;
    padding: 0 0.875rem;
  }
}
</style>
