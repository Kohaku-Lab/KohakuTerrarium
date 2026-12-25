<template>
  <div class="rounded-lg border px-3 py-2 kt-text-caption" :class="warning ? 'border-amber/40 bg-amber/10 text-amber-shadow dark:text-amber-light' : 'border-coral/40 bg-coral/10 text-coral-shadow dark:text-coral'">
    <div class="flex items-center gap-1.5 font-medium mb-1">
      <div class="i-carbon-warning kt-text-body" />
      {{ t(warning ? "studio.creature.validation.warnings" : "studio.creature.validation.title", { count: errors.length }) }}
    </div>
    <ul class="flex flex-col gap-0.5 pl-5 list-disc">
      <li v-for="(e, i) in errors" :key="i" class="kt-text-caption">
        <span v-if="e.field" class="font-mono opacity-80">{{ e.field }}:</span>
        {{ inPageLanguage(e, "message") }}
      </li>
    </ul>
  </div>
</template>

<script setup>
import { inPageLanguage } from "@/platform/api/said"
import { useI18n } from "@/platform/i18n/i18n"

const { t } = useI18n()

defineProps({
  errors: { type: Array, required: true },
  warning: Boolean,
})
</script>
