<template>
  <LaterDialog v-model="open" :title="t('shortcuts.title')" width="460px" :close-on-click-modal="true" append-to-body>
    <div class="flex flex-col gap-3 kt-text-body">
      <section v-for="group in groups" :key="group.label" class="flex flex-col gap-1.5">
        <h3 class="kt-text-micro font-semibold uppercase tracking-wide text-warm-400">
          {{ group.label }}
        </h3>
        <div v-for="row in group.rows" :key="row.keys.join('+')" class="flex items-center gap-3">
          <div class="flex-1 text-warm-700 dark:text-warm-300">{{ row.desc }}</div>
          <div class="flex gap-1 font-mono kt-text-caption">
            <kbd v-for="k in row.keys" :key="k" class="px-1.5 py-0.5 rounded bg-warm-100 dark:bg-warm-800 border border-warm-200 dark:border-warm-700 text-warm-700 dark:text-warm-200">{{ k }}</kbd>
          </div>
        </div>
      </section>
    </div>
  </LaterDialog>
</template>

<script setup>
import { computed, onMounted, onUnmounted, ref } from "vue"

import LaterDialog from "@/design/dialog/LaterDialog.vue"
import { MOD_KEY } from "@/platform/keyboard/keyNames"
import { useSendKey } from "@/platform/keyboard/send/useSendKey"
import { usePaletteStore } from "@/state/palette/palette"
import { useI18n } from "@/platform/i18n/i18n"

/** The keys that work on this page now, opened with "?". */
const { t } = useI18n()
const palette = usePaletteStore()
const { choice } = useSendKey()
const open = ref(false)

const mod = MOD_KEY

/** The commands of the palette that have a key: those of the session on screen, and those of extensions. */
const commandGroups = computed(() => {
  const rows = (prefix) => palette.commands.filter((c) => c.shortcut && c.id.startsWith(prefix)).map((c) => ({ desc: c.label, keys: c.shortcut.split("+").map((key) => (key === "Ctrl" || key === "Meta" ? mod : key)) }))
  return [
    { label: t("shortcuts.session"), rows: rows("session:") },
    { label: t("shortcuts.extensions"), rows: rows("ext:") },
  ].filter((group) => group.rows.length)
})

const groups = computed(() => [
  {
    label: t("shortcuts.global"),
    rows: [
      { desc: t("shortcuts.palette"), keys: [mod, "K"] },
      { desc: t("shortcuts.help"), keys: ["?"] },
      { desc: t("shortcuts.region"), keys: ["F6"] },
      { desc: t("shortcuts.rename"), keys: ["F2"] },
      { desc: t("shortcuts.letGo"), keys: ["Ctrl", "Alt"] },
    ],
  },
  ...commandGroups.value,
  {
    label: t("shortcuts.zoom"),
    rows: [
      { desc: t("shortcuts.zoomIn"), keys: [mod, "Shift", ">"] },
      { desc: t("shortcuts.zoomOut"), keys: [mod, "Shift", "<"] },
      { desc: t("shortcuts.zoomReset"), keys: [mod, "Shift", "0"] },
      { desc: t("shortcuts.paneText"), keys: [mod, "+ − 0"] },
    ],
  },
  {
    label: t("shortcuts.chat"),
    rows: [...(choice.value === "line" ? [] : [{ desc: t("shortcuts.send"), keys: ["Enter"] }]), { desc: t("shortcuts.sendAlways"), keys: [mod, "Enter"] }, ...(choice.value === "line" ? [{ desc: t("shortcuts.newline"), keys: ["Enter"] }] : []), { desc: t("shortcuts.newline"), keys: ["Shift", "Enter"] }, { desc: t("shortcuts.interrupt"), keys: ["Esc"] }, { desc: t("voice.shortcut"), keys: ["Ctrl", "Shift", "Space"] }],
  },
])

function _isEditable(el) {
  if (!el) return false
  if (el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.tagName === "SELECT") return true
  return el.isContentEditable
}

function onKeyDown(e) {
  if (e.key !== "?" || e.ctrlKey || e.metaKey || e.altKey) return
  if (_isEditable(e.target)) return
  e.preventDefault()
  open.value = true
}

onMounted(() => window.addEventListener("keydown", onKeyDown))
onUnmounted(() => window.removeEventListener("keydown", onKeyDown))
</script>
