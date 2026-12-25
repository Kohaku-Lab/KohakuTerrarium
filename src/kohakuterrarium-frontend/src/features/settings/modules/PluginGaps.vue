<template>
  <details v-if="lines.length" class="px-4 pb-3 -mt-1 kt-text-caption text-warm-600 dark:text-warm-300" data-test="gaps">
    <FoldSummary>{{ t(`${WORDS}.label`) }}</FoldSummary>
    <dl class="mt-1.5 flex flex-col gap-1.5 pl-4">
      <div v-for="line in lines" :key="line.what" :data-gap="line.what">
        <dt class="inline font-medium">{{ line.label }}</dt>
        <dd class="inline ml-1.5">
          {{ line.doc }}
          <span v-if="line.names" class="font-mono break-words">{{ line.names }}</span>
        </dd>
      </div>
    </dl>
  </details>
</template>

<script setup>
import { computed } from "vue"

import FoldSummary from "@/design/text/FoldSummary.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** What a guard that is on cannot hold back; one without words here is left out. */
const props = defineProps({
  name: { type: String, required: true },
  gaps: { type: Array, required: true },
})

const { t } = useI18n()
const WORDS = `settings.moduleInfo.plugin.${props.name}.gap`

const lines = computed(() =>
  props.gaps
    .map(({ what, names = [] }) => ({
      what,
      label: t(`${WORDS}.${what}.label`),
      doc: t(`${WORDS}.${what}.doc`),
      names: names.join(", "),
    }))
    .filter(({ what, label }) => label !== `${WORDS}.${what}.label`),
)
</script>
