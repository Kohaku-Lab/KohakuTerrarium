<template>
  <div class="flex flex-col gap-3" data-test="look-preview">
    <div class="look-preview__stage kt-v2-canvas kt-v2-edge border rounded-xl">
      <ActingFigure v-if="look" :look="played" situation="busy" :size="150" />
      <span v-else class="i-carbon-image text-3xl text-warm-500 self-center" />
    </div>
    <div v-if="look" class="flex items-center gap-1.5 flex-wrap" role="radiogroup" :aria-label="t('gems.look.preview')">
      <button v-for="act in acts" :key="act" type="button" role="radio" :aria-checked="act === shown" class="kt-tap-around h-7 px-2.5 rounded-full kt-text-caption" :class="act === shown ? 'bg-iolite/16 text-iolite dark:text-iolite-light font-medium' : 'text-warm-700 dark:text-warm-300 hover:bg-warm-300/50 dark:hover:bg-warm-700/50'" :data-test="`look-act-${act}`" @click="wanted = act">{{ t(`gems.look.part.${act}`) }}</button>
      <span class="ml-auto flex items-center gap-1.5">
        <span v-for="size in [32, 20]" :key="size" class="rounded-full overflow-hidden shrink-0" :style="{ width: `${size}px`, height: `${size}px`, backgroundColor: look.color }"><img :src="look.files.face || undefined" alt="" class="block w-full h-full" /></span>
      </span>
    </div>
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import ActingFigure from "@/features/looks/figure/ActingFigure.vue"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/gemsTexts"

/** A look in the making as it will stand in the chat, act by act, and its face in small. */
const props = defineProps({ look: { type: Object, default: null } })
const { t } = useI18n()

const ACTS = ["still", "work", "wait", "idle", "sleep"]
const acts = computed(() => ACTS.filter((act) => act in props.look.files))
const wanted = ref("work")
const shown = computed(() => (acts.value.includes(wanted.value) ? wanted.value : "still"))
/** The look with the act that is shown as the only thing it does, over and over. */
const played = computed(() => {
  const loop = props.look.loops[shown.value]
  const files = props.look.files
  return {
    loops: loop ? { work: loop } : {},
    files: {
      get still() {
        return files.still
      },
      get work() {
        return files[shown.value]
      },
    },
  }
})
</script>

<style scoped>
.look-preview__stage {
  display: flex;
  align-items: flex-end;
  justify-content: center;
  height: 13.5rem;
  overflow: hidden;
}
</style>
