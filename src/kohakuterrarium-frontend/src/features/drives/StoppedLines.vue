<template>
  <template v-if="record.stopped">
    <span v-if="why" class="block min-w-0 truncate kt-text-caption text-warm-600 dark:text-warm-300" :title="why" data-test="drive-why">{{ why }}</span>
    <span v-if="record.stopped.last" class="block min-w-0 truncate kt-text-caption text-warm-500" :title="record.stopped.last" data-test="drive-last">{{ record.stopped.last }}</span>
  </template>
</template>

<script setup>
import { computed } from "vue"

import { useDriveText } from "@/features/drives/store/useDriveText"

/** In a row of a drive that stopped: why, and what its last turn said. */
const props = defineProps({ record: { type: Object, required: true } })
const words = useDriveText()
const why = computed(() => words.why(props.record.stopped))
</script>
