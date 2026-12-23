<template>
  <div class="flex gap-2 px-1 pb-1" data-test="say-about">
    <button v-for="what in ['fix', 'explain']" :key="what" type="button" class="kt-v2-line flex-1 min-w-0 h-11 px-3 truncate border rounded-xl text-[15px] font-medium text-iolite dark:text-iolite-light active:bg-warm-200/60 dark:active:bg-warm-800" :data-test="`say-${what}`" @click="$emit('say', t(`reference.${what}Said`))">{{ t(`reference.${what}`) }}</button>
  </div>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/** What can be sent at once about the chosen lines; `say` brings the words. */
defineEmits(["say"])
const { t } = useI18n()
</script>
