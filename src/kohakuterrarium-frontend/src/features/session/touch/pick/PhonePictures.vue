<template>
  <section class="kt-v2-line border-b" data-test="model-pictures">
    <button type="button" class="w-full min-h-14 px-4 py-2 flex items-center gap-2.5 text-left active:bg-warm-200/60 dark:active:bg-warm-800" :aria-expanded="open" data-test="pictures-now" @click="open = !open">
      <span class="i-carbon-image shrink-0 text-warm-500" aria-hidden="true" />
      <span class="flex-1 min-w-0">
        <span class="block kt-text-caption text-warm-600 dark:text-warm-400">{{ t("pictureModel.pictures") }}</span>
        <span class="block kt-text-body font-medium text-warm-800 dark:text-warm-100 break-words"
          >{{ told.name }} <span class="kt-text-caption font-normal text-warm-600 dark:text-warm-400">· {{ whose }}</span></span
        >
      </span>
      <span class="shrink-0 text-warm-500" :class="open ? 'i-carbon-chevron-up' : 'i-carbon-chevron-down'" aria-hidden="true" />
    </button>
    <CreaturePictures v-if="open" class="px-2 pb-3" :pictures="pictures" />
  </section>
</template>

<script setup>
import { computed, ref } from "vue"

import CreaturePictures from "@/features/models/pictures/CreaturePictures.vue"
import { pictureWords } from "@/features/models/pictures/usePictures"
import { useI18n } from "@/platform/i18n/i18n"

/** Which model draws for a creature, in one row of the phone's model sheet; a tap unfolds the choices. */
const props = defineProps({ pictures: { type: Object, required: true } })

const { t } = useI18n()
const open = ref(false)
const told = computed(() => props.pictures.told.value)
const whose = computed(() => (told.value.works ? pictureWords(told.value, t).slice(told.value.name.length + 3) : t("pictureModel.needsKey")))
</script>
