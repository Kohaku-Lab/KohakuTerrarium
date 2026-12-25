<template>
  <ModalShell @close="$emit('close')">
    <template #title>{{ t("programs.title") }}</template>
    <component :is="connectPanel" v-if="connectPanel" :session-id="locked" :prefer="shown" @added="$emit('close')" @opened="$emit('close')" @talk="$emit('close')" />
  </ModalShell>
</template>

<script setup>
import ModalShell from "@/design/ModalShell.vue"
import { connectPanel } from "@/state/connect/connectPanel"
import { useI18n } from "@/platform/i18n/i18n"

/** Connect Claude Code, Codex, agy and others from the graph: about its session where it shows one alone. */
const props = defineProps({ view: { type: Object, required: true } })
defineEmits(["close"])

const { t } = useI18n()
const shown = props.view.isSample ? "" : props.view.effectiveSessionId || props.view.model.sessions[0]?.id || ""
const locked = props.view.lockedSession && shown ? shown : null
</script>
