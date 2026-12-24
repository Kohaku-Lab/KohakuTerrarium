<template>
  <button v-bind="$attrs" type="button" class="shrink-0 inline-flex items-center justify-center" :title="hint" :aria-label="name" aria-haspopup="dialog" :aria-expanded="!!anchor" :data-test="`text-size-${place}`" @click.stop="anchor = buttonMenuAnchor($event)"><span class="i-carbon-text-scale" /></button>
  <Teleport v-if="anchor" to="body">
    <div ref="backdropEl" class="fixed inset-0 z-[3000]" @pointerdown.self="anchor = null" @contextmenu.prevent.self="anchor = null">
      <div ref="panelEl" class="absolute rounded-lg border border-solid border-warm-200 dark:border-warm-700 bg-white dark:bg-warm-900 shadow-xl px-2 pt-1.5 pb-1" role="dialog" :aria-label="name" data-test="text-size-panel">
        <div class="px-1 kt-text-caption text-warm-500">{{ t(`textSize.place.${place}`) }}</div>
        <TextSizeSteps :place="place" />
      </div>
    </div>
  </Teleport>
</template>

<script setup>
import { computed, ref } from "vue"

import { buttonMenuAnchor, useFloatingMenu } from "@/design/menu/useFloatingMenu"
import TextSizeSteps from "@/design/textSize/TextSizeSteps.vue"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/** The quiet button in the head of a pane that opens the text size of its place. */
defineOptions({ inheritAttrs: false })
const props = defineProps({ place: { type: String, required: true } })

const { t } = useI18n()
const { isCompact } = useDensity()
const name = computed(() => t("textSize.of", { place: t(`textSize.place.${props.place}`) }))
const hint = computed(() => (isCompact.value ? name.value : `${name.value} · ${t("textSize.keys")}`))

const anchor = ref(null)
const backdropEl = ref(null)
const panelEl = ref(null)
useFloatingMenu({ backdropEl, menuEl: panelEl, anchor: () => anchor.value, gap: 8, onClose: () => (anchor.value = null) })
</script>
