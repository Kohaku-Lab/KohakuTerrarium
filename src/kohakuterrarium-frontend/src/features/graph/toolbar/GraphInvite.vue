<template>
  <ModalShell @close="$emit('close')">
    <template #title>{{ t("guests.title") }}</template>
    <div class="flex flex-col gap-3">
      <label v-if="view.model.sessions.length > 1 && !view.lockedSession && !view.isSample" class="flex flex-col gap-1 kt-text-body">
        <span class="text-warm-500">{{ t("graph.field.session") }}</span>
        <select id="graph-invite-session" v-model="sessionId" class="kt-graph-select">
          <option v-for="s in view.model.sessions" :key="s.id" :value="s.id">{{ s.name }}</option>
        </select>
      </label>
      <InvitePanel :session-id="sessionId" @opened="$emit('close')" />
    </div>
  </ModalShell>
</template>

<script setup>
import { ref } from "vue"

import ModalShell from "@/design/ModalShell.vue"
import InvitePanel from "@/features/symbionts/guests/InvitePanel.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** The graph's "Invite an agent": the invite panel for one of the sessions on screen, or for the whole KT. */
const props = defineProps({ view: { type: Object, required: true } })
defineEmits(["close"])

const { t } = useI18n()
const sessionId = ref(props.view.isSample ? null : props.view.effectiveSessionId || props.view.model.sessions[0]?.id || null)
</script>
