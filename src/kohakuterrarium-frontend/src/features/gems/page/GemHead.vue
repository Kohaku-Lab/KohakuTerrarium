<template>
  <div class="min-w-0 flex items-center gap-2.5">
    <GemFace :look="gem.look" :state="gem.state" :size="32" class="shrink-0" />
    <div class="min-w-0">
      <h1 class="m-0 truncate kt-text-emphasis leading-[1.25rem] font-semibold text-warm-800 dark:text-warm-100" data-test="gem-title">{{ gem.name }}</h1>
      <p class="m-0 truncate kt-text-caption leading-[1.125rem]" :class="gem.state === 'working' ? 'text-aquamarine-shadow dark:text-aquamarine-light' : 'text-warm-600 dark:text-warm-400'" :title="says" data-test="gem-state">{{ says }}</p>
    </div>
  </div>
</template>

<script setup>
import GemFace from "@/features/gems/face/GemFace.vue"

/** Who the page of a Gems is about, and what it does now or when it wakes. */
defineProps({ gem: { type: Object, required: true }, says: { type: String, default: "" } })
</script>
