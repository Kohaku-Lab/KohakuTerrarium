<template>
  <section class="max-w-4xl mx-auto w-full px-8 py-6 tight:px-4 tight:py-3 flex flex-col gap-5 tight:gap-4">
    <header class="flex flex-wrap items-center gap-x-4 gap-y-1 tight:gap-y-2">
      <h2 class="kt-section-title flex-1 basis-40 kt-text-title font-semibold text-warm-800 dark:text-warm-100 tight:hidden">{{ title }}</h2>
      <slot name="aside" />
      <p v-if="hint" class="m-0 basis-full tight:-order-1 kt-text-body text-warm-500 leading-relaxed [text-wrap:pretty]">{{ hint }}</p>
    </header>
    <div v-if="error" class="kt-v2-b rounded-lg border border-coral/30 bg-coral/10 px-3 py-2 kt-text-body text-coral-shadow dark:text-coral-light" role="alert">{{ error }}</div>
    <div v-else-if="status" class="kt-v2-b rounded-lg border border-aquamarine/30 bg-aquamarine/10 px-3 py-2 kt-text-body text-aquamarine-shadow dark:text-aquamarine-light" role="status">{{ status }}</div>
    <slot v-if="bare" />
    <div v-else class="kt-v2-card p-5 tight:p-3 overflow-x-auto"><slot /></div>
    <footer v-if="$slots.actions" class="kt-v2-canvas kt-v2-line sticky bottom-0 flex items-center gap-2 py-3 border-t"><slot name="actions" /></footer>
  </section>
</template>

<script setup>
/**
 * Frame of one v2 settings section: title with its controls (`aside`), hint, error / status line, body and a save bar. On a touch page the page bar carries the title.
 * `bare` leaves the body without the card, for sections made of cards of their own.
 */
defineProps({
  title: { type: String, required: true },
  hint: { type: String, default: "" },
  error: { type: String, default: "" },
  status: { type: String, default: "" },
  bare: { type: Boolean, default: false },
})
</script>
