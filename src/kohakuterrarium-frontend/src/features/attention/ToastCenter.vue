<template>
  <div class="fixed bottom-[calc(1rem+env(safe-area-inset-bottom)+var(--kt-keyboard,0px))] right-[calc(1rem+env(safe-area-inset-right))] flex flex-col gap-2 z-[9999] pointer-events-none">
    <div v-for="t in notifications.toasts.slice(-6)" :key="t.id" class="min-w-64 max-w-96 rounded-lg border border-solid px-3 py-2 text-xs shadow-lg backdrop-blur bg-white/95 dark:bg-warm-900/95 pointer-events-auto flex items-start gap-2" :class="levelBorder(t.level)">
      <div :class="levelIcon(t.level)" class="text-base shrink-0 mt-0.5" />
      <div class="flex-1 min-w-0">
        <div v-if="t.title" class="font-medium text-warm-700 dark:text-warm-300 truncate">
          {{ t.title }}
        </div>
        <div v-if="t.body" class="text-warm-600 dark:text-warm-400 whitespace-pre-wrap break-words">
          {{ t.body }}
        </div>
      </div>
      <button v-for="action in t.actions" :key="action.label" type="button" class="shrink-0 font-medium text-iolite dark:text-iolite-light hover:underline max-sm:min-h-11 max-sm:-my-3.5 max-sm:px-2" data-test="toast-action" @click="act(t, action)">{{ action.label }}</button>
      <button class="text-warm-400 hover:text-warm-600 dark:hover:text-warm-300 shrink-0" :title="i18n.t('toast.dismiss')" @click="notifications.dismiss(t.id)">
        <div class="i-carbon-close text-[11px]" />
      </button>
    </div>
  </div>
</template>

<script setup>
import { useNotificationsStore } from "@/features/attention/store/notifications"
import { useI18n } from "@/platform/i18n/i18n"

const notifications = useNotificationsStore()
const i18n = useI18n()

function act(toast, action) {
  notifications.dismiss(toast.id)
  action.run()
}

function levelBorder(l) {
  return (
    {
      info: "border-iolite/30",
      ok: "border-sage/30",
      warn: "border-amber/40",
      error: "border-coral/40",
    }[l] || "border-warm-200 dark:border-warm-700"
  )
}

function levelIcon(l) {
  return (
    {
      info: "i-carbon-information text-iolite",
      ok: "i-carbon-checkmark text-sage",
      warn: "i-carbon-warning-alt text-amber",
      error: "i-carbon-error text-coral",
    }[l] || "i-carbon-information text-warm-400"
  )
}
</script>
