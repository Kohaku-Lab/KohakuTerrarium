<template>
  <section class="kt-command-answer kt-answer-width max-w-[90%] overflow-hidden rounded-lg border bg-warm-50 dark:bg-warm-800" :class="message.error ? 'border-coral/35 dark:border-coral/40' : 'border-iolite/20 dark:border-iolite/25'" aria-live="polite">
    <header class="flex items-center gap-2 border-b px-3 py-2" :class="message.error ? 'border-coral/20 dark:border-coral/25' : 'border-iolite/15 dark:border-iolite/20'">
      <span class="i-carbon-terminal kt-text-body" :class="message.error ? 'text-coral' : 'text-iolite dark:text-iolite-light'" />
      <code class="min-w-0 truncate kt-text-body font-semibold text-warm-700 dark:text-warm-200">{{ message.command }}</code>
      <span v-if="payload?.title" class="ml-auto truncate kt-text-caption text-warm-500">{{ payload.title }}</span>
    </header>

    <div v-if="message.error" class="whitespace-pre-wrap break-words px-3 py-2 kt-text-caption text-coral-shadow dark:text-coral-light">
      {{ message.error }}
    </div>

    <dl v-else-if="payload?.type === 'info_panel'" class="grid grid-cols-[max-content_minmax(0,1fr)] gap-x-4 gap-y-1.5 px-3 py-2 kt-text-caption">
      <template v-for="field in payload.fields || []" :key="field.key">
        <dt class="text-warm-400">{{ field.key }}</dt>
        <dd class="min-w-0 break-words text-warm-700 dark:text-warm-200">{{ field.value }}</dd>
      </template>
    </dl>

    <ul v-else-if="payload?.type === 'list'" class="list-none max-h-64 overflow-y-auto px-3 py-1.5">
      <li v-for="(item, index) in payload.items || []" :key="`${item.label || 'item'}:${index}`" class="border-b border-warm-200/70 py-1.5 last:border-b-0 dark:border-warm-700/70">
        <div class="break-words kt-text-body text-warm-700 dark:text-warm-200">{{ item.label }}</div>
        <div v-if="item.description" class="break-words kt-text-caption text-warm-500">{{ item.description }}</div>
      </li>
    </ul>

    <div v-else-if="message.content" class="max-h-96 overflow-y-auto whitespace-pre-wrap break-words px-3 py-2 font-mono kt-text-body text-warm-700 dark:text-warm-200">
      {{ message.content }}
    </div>

    <div v-else class="px-3 py-2 kt-text-caption text-warm-500">{{ t("chat.command.completed") }}</div>
  </section>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  message: { type: Object, required: true },
})

const { t } = useI18n()
const payload = computed(() => {
  const data = props.message.data
  return data && typeof data === "object" ? data : null
})
</script>
