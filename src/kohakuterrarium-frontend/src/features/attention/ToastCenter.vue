<template>
  <div ref="stack" role="status" data-over-all class="fixed right-[calc(1rem+env(safe-area-inset-right))] flex flex-col gap-2 z-[9999] pointer-events-none" :style="{ bottom }">
    <div v-for="t in notifications.toasts.slice(-6)" :key="t.id" class="min-w-64 max-w-96 rounded-lg border border-solid px-3 py-2 kt-text-caption shadow-lg backdrop-blur bg-white/95 dark:bg-warm-900/95 pointer-events-auto flex items-start gap-2" :class="levelBorder(t.level)">
      <div :class="levelIcon(t.level)" class="kt-text-emphasis shrink-0 mt-0.5" />
      <div class="flex-1 min-w-0">
        <div v-if="t.title" class="font-medium text-warm-700 dark:text-warm-300 truncate">
          {{ t.title }}
        </div>
        <div v-if="t.body" class="text-warm-600 dark:text-warm-400 whitespace-pre-wrap break-words">
          {{ t.body }}
        </div>
      </div>
      <button v-for="action in t.actions" :key="action.label" type="button" class="shrink-0 font-medium text-iolite dark:text-iolite-light hover:underline max-sm:min-h-11 max-sm:-my-3.5 max-sm:px-2" data-test="toast-action" @click="act(t, action)">{{ action.label }}</button>
      <button class="text-warm-400 hover:text-warm-600 dark:hover:text-warm-300 shrink-0" :title="i18n.t('toast.dismiss')" :aria-label="i18n.t('toast.dismiss')" @click="notifications.dismiss(t.id)">
        <div class="i-carbon-close kt-text-caption" />
      </button>
    </div>
  </div>
</template>

<script setup>
import { onBeforeUnmount, ref, watch } from "vue"

import { useNotificationsStore } from "@/state/attention/notifications"
import { aboveBars } from "@/features/pointing/where"
import { ownPx, ownRect } from "@/platform/device/pageZoom"
import { useSoftKeyboard } from "@/platform/device/useSoftKeyboard"
import { useI18n } from "@/platform/i18n/i18n"

const notifications = useNotificationsStore()
const i18n = useI18n()

// ── Above the composer or the navigation it would cover ──────────
const { covered } = useSoftKeyboard()
const stack = ref(null)
const bottom = ref("")
let frame = 0

/** Every frame while one is shown: the composer grows, and another page may open. */
function follow() {
  frame = notifications.toasts.length ? requestAnimationFrame(follow) : 0
  const { left, right } = stack.value.getBoundingClientRect()
  const bars = [...document.querySelectorAll("[data-bottom-bar]")].map((bar) => bar.getBoundingClientRect()).filter((bar) => bar.left < right && bar.right > left)
  bottom.value = `calc(${aboveBars(bars.map(ownRect), ownPx(window.innerHeight - covered.value))} + ${ownPx(covered.value)}px)`
}

watch(
  () => notifications.toasts.length,
  () => frame || follow(),
  { flush: "post" },
)
onBeforeUnmount(() => cancelAnimationFrame(frame))

function act(toast, action) {
  try {
    action.run()
  } finally {
    notifications.dismiss(toast.id)
  }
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
