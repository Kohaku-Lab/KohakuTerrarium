<template>
  <section class="flex flex-col gap-3" :data-test="testId">
    <div>
      <h3 class="m-0 text-base font-semibold text-warm-800 dark:text-warm-100">{{ question.title.text }}</h3>
      <p v-if="question.detail" class="m-0 mt-1 text-[13px] leading-5 text-warm-500 dark:text-warm-400">{{ question.detail.text }}</p>
    </div>
    <div class="kt-v2-card divide-y divide-[var(--v2-line)] overflow-hidden">
      <button v-for="option in question.options" :key="option.id" type="button" class="w-full min-h-14 px-4 py-3 flex items-start gap-3 border-none bg-transparent text-left enabled:hover:bg-warm-100 dark:enabled:hover:bg-warm-800/60 disabled:opacity-60" :disabled="!!busy" :data-test="`${testId}-${option.id}`" @click="$emit('pick', option.id)">
        <span class="flex-1 min-w-0">
          <span class="block text-sm font-medium text-warm-800 dark:text-warm-100">{{ option.title.text }}</span>
          <span class="block text-[13px] leading-5 text-warm-500 dark:text-warm-400">{{ option.detail.text }}</span>
        </span>
        <span :class="busy === option.id ? 'i-carbon-circle-dash animate-spin' : 'i-carbon-chevron-right'" class="mt-1 shrink-0 text-warm-400" aria-hidden="true" />
      </button>
    </div>
  </section>
</template>

<script setup>
/** One question with a few answers, each with what it means. `busy` is the answer being carried out. */
defineProps({
  question: { type: Object, required: true },
  busy: { type: String, default: "" },
  testId: { type: String, required: true },
})
defineEmits(["pick"])
</script>
