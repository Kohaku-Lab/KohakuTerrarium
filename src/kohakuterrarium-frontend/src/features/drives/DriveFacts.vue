<template>
  <dl class="grid grid-cols-[minmax(0,auto)_minmax(0,1fr)] gap-x-3 gap-y-1">
    <template v-for="fact in facts" :key="fact.key">
      <dt class="text-warm-400">{{ fact.label }}</dt>
      <dd class="min-w-0 break-words whitespace-pre-wrap text-warm-700 dark:text-warm-300" :data-test="`drive-fact-${fact.key}`">
        <DriveFacts v-if="fact.inner" :value="fact.inner" />
        <ul v-else-if="fact.lines" class="m-0 p-0 list-none flex flex-col gap-0.5">
          <li v-for="(line, i) in fact.lines" :key="i">{{ line }}</li>
        </ul>
        <template v-else>{{ fact.text }}</template>
      </dd>
    </template>
  </dl>
</template>

<script setup>
import { computed } from "vue"

import { useDriveText } from "@/features/drives/store/useDriveText"
import { factsOf } from "@/features/drives/store/driveFacts"

/** What an object of a drive says, such as its spec: a line for each thing in it, in words. */
const props = defineProps({ value: { type: Object, required: true } })

const words = useDriveText()
const facts = computed(() => factsOf(props.value, words))
</script>
