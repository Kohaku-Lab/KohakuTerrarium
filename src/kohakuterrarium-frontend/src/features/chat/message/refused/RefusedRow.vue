<template>
  <div class="flex flex-wrap items-center gap-x-3 gap-y-2 py-2 px-3" data-test="refused">
    <div class="flex-1 min-w-48">
      <div class="flex items-baseline gap-2">
        <span class="font-bold kt-text-body">&#x2717;</span>
        <span class="font-semibold kt-text-body">{{ errorTitle(t, message) }}</span>
      </div>
      <p v-if="text" class="m-0 mt-1 kt-text-caption">{{ text }}</p>
      <div v-if="command" class="mt-1.5 flex flex-wrap items-center gap-2">
        <code class="font-mono kt-text-code select-all break-all" data-test="refused-command">{{ command }}</code>
        <KButton size="sm" variant="secondary" data-action="refused-copy" @click="copy(command)">{{ t(copied ? "setup.copied" : "setup.copy") }}</KButton>
      </div>
      <p v-if="command && ways.model" class="m-0 mt-1.5 kt-text-caption">{{ refusalKept(t, refusal) }}</p>
      <p v-if="refusal.note" class="m-0 mt-1 kt-text-caption break-words opacity-80">{{ refusal.note }}</p>
      <p v-if="refusal.said" class="m-0 mt-1 kt-text-caption font-mono break-words opacity-80">{{ refusalReason(t, refusal) }}</p>
      <p v-if="more" class="m-0 mt-1 kt-text-caption font-mono break-words whitespace-pre-wrap opacity-80">{{ more }}</p>
    </div>
    <div v-if="buttons.length" class="flex flex-wrap gap-2">
      <KButton v-for="(button, i) in buttons" :key="button.name" size="sm" :variant="i ? 'secondary' : 'primary'" :data-action="`refused-${button.name}`" @click="button.run">{{ button.label || t(`chat.refused.${button.name}`) }}</KButton>
    </div>
  </div>
</template>

<script setup>
import { computed, inject } from "vue"

import KButton from "@/design/ActionButton.vue"
import { keptProgram, openConnect } from "@/state/connect/openConnect"
import { openSettingsSection } from "@/state/settings/settingsNav"
import { useCopy } from "@/platform/clipboard/useCopy"
import { onThisPhone } from "@/platform/device/phoneApp"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import { errorTitle, refusalKept, refusalText } from "./messageError.js"
import { AFTER_REFUSAL, refusalReason, refusalSteps } from "./refusal.js"
import { linesBehind, toolHelp, toolSettings } from "./refusedTool.js"

/** A turn that ended because the service of its model refused, or a call of `tool` that was refused, and the ways out of it. */
const props = defineProps({
  message: { type: Object, required: true },
  tool: { type: String, default: "" },
})

const { t, locale } = useI18n()
const auth = useAuthStore()
const { copied, copy } = useCopy()
const ways = inject(AFTER_REFUSAL, {})
const refusal = computed(() => props.message.refusal)
// A program that this phone keeps is signed in on the page, not in a terminal.
const kept = computed(() => !props.tool && auth.mayChangeHost && onThisPhone() && keptProgram(refusal.value.command))
const text = computed(() => (kept.value ? "" : props.tool ? toolHelp(t, refusal.value, { tool: props.tool, mayChange: auth.mayChangeHost }) : turnHelp()))
// Only whoever runs this KT can sign in on its computer.
const command = computed(() => !props.tool && !kept.value && auth.mayChangeHost && refusal.value.command)
const more = computed(() => (props.tool ? linesBehind(props.message) : ""))

function turnHelp() {
  return refusalText(t, props.message, locale.value, { mayChange: auth.mayChangeHost, goesOn: !!ways.model })
}

const runs = {
  open: () => openSettingsSection("providers", { anchor: `provider:${refusal.value.provider}` }),
  pay: () => window.open(refusal.value.page, "_blank", "noopener"),
  model: () => ways.model?.(),
  compact: () => ways.compact?.(),
}
const signIn = { name: "sign-in", label: t("kept.signIn"), run: () => openConnect("creature", kept.value) }
const buttons = computed(() =>
  props.tool
    ? toolButtons()
    : [
        ...(kept.value ? [signIn] : []),
        ...refusalSteps(refusal.value)
          .filter((name) => (name === "open" ? auth.mayChangeHost : name === "pay" || ways[name]))
          .map((name) => ({ name, run: runs[name] })),
      ],
)

function toolButtons() {
  const place = auth.mayChangeHost && toolSettings(refusal.value)
  if (!place) return []
  const { section, anchor } = place
  const label = t(section === "mcp" ? "chat.refusedTool.openMcp" : "chat.refused.open")
  return [{ name: "open", label, run: () => openSettingsSection(section, { anchor }) }]
}
</script>
