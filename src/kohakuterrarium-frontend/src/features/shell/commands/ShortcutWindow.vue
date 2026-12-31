<template>
  <LaterDialog v-model="open" :title="t('shortcuts.title')" width="460px" :close-on-click-modal="true" append-to-body>
    <div class="flex flex-col gap-3 kt-text-body">
      <section v-for="group in groups" :key="group.label" class="flex flex-col gap-1.5">
        <h3 class="kt-text-micro font-semibold text-warm-400">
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
import { computed } from "vue"

import LaterDialog from "@/design/dialog/LaterDialog.vue"
import { useShellKind } from "@/platform/device/useShellKind"
import { speakKey } from "@/features/voice/hearing/speakKey"
import { acceleratorKeys } from "@/platform/desktop/accelerator"
import { inOwnWindow } from "@/platform/keyboard/keys/closeKey"
import { useSendKey } from "@/platform/keyboard/send/useSendKey"
import { usePaletteStore } from "@/state/palette/palette"
import { useI18n } from "@/platform/i18n/i18n"

/** The keys that work on this page now. */
const open = defineModel({ type: Boolean, default: false })
// Only what stands in for this window while it loads is closed by the page.
defineEmits(["close"])

const { t } = useI18n()
const palette = usePaletteStore()
const { choice } = useSendKey()

const [mod, shift] = acceleratorKeys("CommandOrControl+Shift")

const { compact } = useShellKind()
/** The touch shell has no tabs. */
const closesTabs = computed(() => inOwnWindow() && !compact.value)

/** The commands of the palette that have a key: those of the session on screen, and those of extensions. */
const commandGroups = computed(() => {
  const rows = (prefix) => palette.commands.filter((c) => c.shortcut && c.id.startsWith(prefix)).map((c) => ({ desc: c.label, keys: acceleratorKeys(c.shortcut.replace(/\b(Ctrl|Meta)(?=\+)/g, "CommandOrControl")) }))
  return [
    { label: t("shortcuts.session"), rows: rows("session:") },
    { label: t("shortcuts.extensions"), rows: rows("ext:") },
  ].filter((group) => group.rows.length)
})

const groups = computed(() => [
  {
    label: t("shortcuts.global"),
    rows: [{ desc: t("shortcuts.palette"), keys: [mod, "K"] }, { desc: t("shortcuts.help"), keys: ["?"] }, ...(closesTabs.value ? [{ desc: t("shell.tab.closeTab"), keys: [mod, "W"] }] : []), { desc: t("shortcuts.region"), keys: ["F6"] }, { desc: t("shortcuts.rename"), keys: ["F2"] }, { desc: t("shortcuts.letGo"), keys: acceleratorKeys("Control+Alt") }],
  },
  ...commandGroups.value,
  {
    label: t("shortcuts.zoom"),
    rows: [
      { desc: t("shortcuts.zoomIn"), keys: [mod, shift, ">"] },
      { desc: t("shortcuts.zoomOut"), keys: [mod, shift, "<"] },
      { desc: t("shortcuts.zoomReset"), keys: [mod, shift, "0"] },
      { desc: t("shortcuts.paneText"), keys: [mod, "+ − 0"] },
    ],
  },
  {
    label: t("shortcuts.chat"),
    rows: [...(choice.value === "line" ? [] : [{ desc: t("shortcuts.send"), keys: ["Enter"] }]), { desc: t("shortcuts.sendAlways"), keys: [mod, "Enter"] }, ...(choice.value === "line" ? [{ desc: t("shortcuts.newline"), keys: ["Enter"] }] : []), { desc: t("shortcuts.newline"), keys: [shift, "Enter"] }, { desc: t("shortcuts.interrupt"), keys: ["Esc"] }, { desc: t("voice.shortcut"), keys: acceleratorKeys(speakKey()) }],
  },
])
</script>
