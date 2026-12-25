<template>
  <div class="px-4 py-3 flex items-center gap-4" :class="inline ? 'flex-wrap gap-y-2' : 'flex-wrap gap-y-2 max-md:flex-col max-md:items-stretch max-md:gap-2'">
    <div class="flex-1 min-w-0 [overflow-wrap:anywhere]" :class="inline ? 'basis-22' : wraps ? 'md:basis-36' : 'md:basis-48'">
      <div :id="nameId" class="kt-text-body font-medium" :class="off ? 'text-warm-500' : 'text-warm-800 dark:text-warm-100'">{{ title }}</div>
      <div v-if="hint" :id="hintId" class="kt-text-caption mt-0.5 text-warm-500 break-words">{{ hint }}</div>
      <slot name="detail" />
      <div v-if="status" class="kt-text-caption mt-1" :class="TONES[tone]" data-row-status>{{ status }}</div>
    </div>
    <div v-if="$slots.default" ref="controlEl" class="max-w-full flex items-center gap-2 max-md:flex-wrap empty:hidden" :class="[wraps ? 'min-w-0' : 'shrink-0', atEnd ? 'md:ml-auto' : '']"><slot /></div>
  </div>
</template>

<script setup>
import { ref, useId } from "vue"

import { useRowName } from "@/design/settings/useRowName"

/**
 * One setting: title, hint and an optional status line on the left, its control on the right.
 * The control drops under the text on phones and where the text gets too narrow, unless `inline` (a switch is small enough to stay as long as the title has some room).
 * With `wraps` the control may shrink too; `atEnd` keeps it at the right end also under the text, as figures one compares. `off`: the setting has no effect at present, and is quiet but readable.
 */
defineProps({
  title: { type: String, required: true },
  hint: { type: String, default: "" },
  status: { type: String, default: "" },
  tone: { type: String, default: "muted", validator: (v) => ["muted", "ok", "warn", "error"].includes(v) },
  inline: { type: Boolean, default: false },
  wraps: { type: Boolean, default: false },
  atEnd: { type: Boolean, default: false },
  off: { type: Boolean, default: false },
})

const nameId = useId()
const hintId = useId()
const controlEl = ref(null)
useRowName(controlEl, nameId, hintId)

const TONES = {
  muted: "text-warm-500",
  ok: "text-aquamarine-shadow dark:text-aquamarine-light",
  warn: "text-amber-shadow dark:text-amber-light",
  error: "text-coral-shadow dark:text-coral-light",
}
</script>
