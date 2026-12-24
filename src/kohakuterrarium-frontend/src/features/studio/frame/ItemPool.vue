<template>
  <div class="h-full flex flex-col">
    <!-- Optional pool header with title + search -->
    <div v-if="title || searchable" class="kt-v2-line shrink-0 px-3 py-2 border-b">
      <div v-if="title" class="kt-text-micro uppercase tracking-wider font-medium text-warm-500 mb-1.5">
        {{ title }}
      </div>
      <div v-if="searchable" class="relative">
        <div class="i-carbon-search absolute left-2 top-1/2 -translate-y-1/2 text-warm-400 kt-text-caption" />
        <input :value="searchValue" type="text" :placeholder="searchPlaceholder || t('touch.lab.search')" class="kt-v2-edge w-full pl-7 pr-2 py-1 kt-text-body rounded-lg bg-[var(--v2-card)] border text-warm-800 dark:text-warm-200 placeholder:text-warm-500 focus:outline-none focus:border-iolite" @input="$emit('update:searchValue', $event.target.value)" />
      </div>
    </div>
    <!-- Scrollable content -->
    <div class="flex-1 min-h-0 overflow-y-auto">
      <slot />
    </div>
  </div>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

defineProps({
  title: { type: String, default: "" },
  searchable: { type: Boolean, default: false },
  searchValue: { type: String, default: "" },
  searchPlaceholder: { type: String, default: "" },
})

defineEmits(["update:searchValue"])
const { t } = useI18n()
</script>
