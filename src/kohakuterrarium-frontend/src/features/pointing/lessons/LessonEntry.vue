<template>
  <button v-if="hasLesson(id)" type="button" class="shrink-0 flex items-center justify-center rounded-lg text-warm-500 hover:text-iolite dark:hover:text-iolite-light hover:bg-iolite/10" :class="byFinger ? 'w-11 h-11 kt-text-title' : small ? 'w-5 h-5 kt-text-caption' : 'w-7 h-7 kt-text-emphasis'" :title="t('lesson.show')" :aria-label="t('lesson.show')" :data-test="`lesson-${id}`" @click="askLesson(id, t)"><span class="i-carbon-idea" aria-hidden="true" /></button>
</template>

<script setup>
import { askLesson, hasLesson } from "@/features/pointing/lessons/lessons"
import { useLesson } from "@/features/pointing/lessons/useLesson"
import { useShellKind } from "@/platform/device/useShellKind"
import { useI18n } from "@/platform/i18n/i18n"

/** Where a page shows lesson `id` again. The page opens it once by itself, unless it is `busy`. */
const props = defineProps({
  id: { type: String, required: true },
  busy: { type: Boolean, default: false },
  small: { type: Boolean, default: false },
})

const { t } = useI18n()
const { byFinger } = useShellKind()
useLesson(props.id, { busy: () => props.busy })
</script>
