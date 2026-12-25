<template>
  <div class="flex flex-col gap-1 min-w-0">
    <pre v-if="raw" class="m-0 p-2 rounded bg-warm-100 dark:bg-warm-800 kt-text-caption font-mono whitespace-pre-wrap break-words text-warm-700 dark:text-warm-300">{{ JSON.stringify(value, null, 2) }}</pre>
    <slot v-else />
    <button type="button" class="self-start kt-text-micro text-warm-500 hover:text-iolite" :aria-expanded="raw" :aria-label="`${of}: ${t('raw.show')}`" data-test="drive-raw" @click="raw = !raw">{{ t(raw ? "raw.hide" : "raw.show") }}</button>
  </div>
</template>

<script setup>
import { ref } from "vue"

import { useDriveText } from "@/features/drives/store/useDriveText"

/** A part of a drive in words, and `value` as it is stored behind one press; `of` names the part. */
defineProps({
  value: { type: [Object, Array], required: true },
  of: { type: String, required: true },
})

const { t } = useDriveText()
const raw = ref(false)
</script>
