<template>
  <div class="kt-loading-part h-full min-h-24 w-full flex items-center justify-center text-warm-400" role="status" :aria-label="t('common.loading')" data-test="loading-part"><span class="i-carbon-circle-dash animate-spin kt-text-h2" aria-hidden="true" /></div>
</template>

<script setup>
import { useSharedT } from "@/platform/i18n/sharedT"

/** Stands where a part of the page will be while its code is still on the way. */
defineOptions({ inheritAttrs: false })

const t = useSharedT()
</script>

<style scoped>
.kt-loading-part {
  animation: kt-loading-in 0.3s ease-out;
}
@keyframes kt-loading-in {
  from {
    opacity: 0;
  }
}
</style>
