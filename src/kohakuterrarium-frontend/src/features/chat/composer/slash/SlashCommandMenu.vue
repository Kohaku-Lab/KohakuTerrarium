<template>
  <div v-if="open" id="slash-command-menu" ref="menuEl" class="absolute inset-x-0 bottom-full z-40 mb-2 max-h-80 overflow-y-auto rounded-xl border border-solid border-warm-200 bg-white shadow-xl dark:border-warm-700 dark:bg-warm-800" role="listbox" :aria-label="t('chat.slash.available')">
    <div v-if="loading" class="px-3 py-2 text-xs text-warm-500">{{ t("chat.slash.loading") }}</div>
    <div v-else-if="error" class="px-3 py-2 text-xs text-coral-shadow dark:text-coral-light" role="alert">{{ t("chat.slash.error") }}</div>
    <div v-else-if="!visualEntries.length" class="px-3 py-2 text-xs text-warm-500">{{ t("chat.slash.empty") }}</div>
    <template v-for="item in visualEntries" :key="item.key">
      <div v-if="item.heading" class="bg-warm-50 px-3 py-1 text-[10px] font-semibold uppercase tracking-wide text-warm-500 dark:bg-warm-900/60">
        {{ item.heading }}
      </div>
      <button v-else :id="`slash-option-${item.visualIndex}`" type="button" role="option" :aria-selected="item.visualIndex === selectedIndex" class="flex w-full items-start gap-3 px-3 py-2 [@media(pointer:coarse)]:py-3 text-left hover:bg-primary-50 dark:hover:bg-primary-950/30" :class="item.visualIndex === selectedIndex ? 'bg-primary-50 dark:bg-primary-950/30' : ''" @mouseenter="$emit('select-index', item.visualIndex)" @click="$emit('choose', item.entry)" @mousedown.prevent>
        <code class="shrink-0 text-xs font-semibold text-primary-700 dark:text-primary-300">/{{ item.entry.name }}</code>
        <span class="min-w-0 flex-1 text-xs text-warm-600 dark:text-warm-300">{{ item.description || t("chat.slash.noDescription") }}</span>
        <span v-if="item.entry.opens" class="i-carbon-arrow-up-right shrink-0 mt-0.5 text-xs text-warm-400" role="img" :title="t('chat.slash.opens')" :aria-label="t('chat.slash.opens')" />
      </button>
    </template>
  </div>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import { useI18n } from "@/platform/i18n/i18n"

/**
 * The list over a composer while its draft is one slash word. Entries with a
 * `group` keep their order and get a heading per group; others are listed as
 * commands, then skills. One that `opens` a page is marked.
 */
const props = defineProps({
  open: { type: Boolean, default: false },
  loading: { type: Boolean, default: false },
  error: { type: String, default: "" },
  entries: { type: Array, default: () => [] },
  selectedIndex: { type: Number, default: 0 },
})

defineEmits(["choose", "select-index"])

const { t, slashCommandDescription, skillDescription } = useI18n()

function descriptionFor(type, entry) {
  if (type === "command") {
    return slashCommandDescription(entry.name, entry.source, entry.origin, entry.description || "")
  }
  return skillDescription(entry)
}

const typeOf = (entry) => entry.type || entry.kind
const HEADINGS = { command: "chat.slash.commands", skill: "chat.slash.skills", skills: "chat.slash.skills" }
const headingOf = (group) => t(HEADINGS[group] || `chat.slash.group.${group}`)

const visualEntries = computed(() => {
  const ordered = props.entries.every((entry) => entry.group) ? props.entries : ["command", "skill"].flatMap((type) => props.entries.filter((entry) => typeOf(entry) === type))
  const items = []
  let shown = null
  ordered.forEach((entry, visualIndex) => {
    const type = typeOf(entry)
    const group = entry.group || type
    if (group !== shown) items.push({ heading: headingOf(group), key: `heading:${group}` })
    shown = group
    items.push({ entry, visualIndex, key: `${type}:${entry.name}`, description: descriptionFor(type, entry) })
  })
  return items
})

const menuEl = ref(null)
watch(
  () => [props.selectedIndex, props.entries],
  ([index]) => {
    if (!menuEl.value) return
    if (index === 0) menuEl.value.scrollTop = 0
    else menuEl.value.querySelector('[aria-selected="true"]')?.scrollIntoView?.({ block: "nearest" })
  },
  { flush: "post" },
)
</script>
