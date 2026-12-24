<template>
  <div class="flex flex-col gap-4">
    <header class="flex flex-col gap-1">
      <div class="flex items-center gap-2 min-w-0">
        <span :class="[groupIcon(group.kind), group.kind === 'control' ? 'text-iolite' : 'text-warm-500']" class="kt-text-body" />
        <SiteChip v-if="group.kind === 'host'" :node-id="group.key" always-show />
        <span v-else class="kt-text-body font-semibold text-warm-800 dark:text-warm-100 truncate">{{ groupTitle(group, t) }}</span>
      </div>
      <div class="kt-text-caption text-warm-500">{{ t("graph.group.counts", { n: group.creatureIds.length, busy: group.busy }) }}</div>
    </header>

    <div class="flex flex-wrap gap-1.5">
      <button class="kt-graph-action" @click="view.toggleCollapse(group.id)"><span :class="group.collapsed ? 'i-carbon-expand-categories' : 'i-carbon-collapse-categories'" />{{ group.collapsed ? t("graph.group.expand") : t("graph.group.collapse") }}</button>
      <template v-if="session">
        <button class="kt-graph-action" @click="view.setSession(session.id)"><span class="i-carbon-zoom-in-area" />{{ t("graph.action.focusSession") }}</button>
        <button class="kt-graph-action" @click="actions.openChatTab(session.id)"><span class="i-carbon-launch" />{{ t("graph.action.openTab") }}</button>
      </template>
    </div>

    <section class="flex flex-col gap-1">
      <h4 class="kt-graph-section">{{ t("graph.section.members") }}</h4>
      <button v-for="m in members" :key="m.id" class="flex items-center gap-2 kt-text-caption text-left hover:underline" @click="view.select('creature', m.id)">
        <span :class="statusStyle(shownStatus(m)).text" :title="statusText(m)">{{ statusStyle(shownStatus(m)).glyph }}</span>
        <span class="truncate">{{ m.name }}</span>
      </button>
    </section>

    <section v-if="session" class="pt-2 border-t border-warm-200 dark:border-warm-700">
      <button class="kt-graph-action kt-graph-action--danger" @click="stop"><span class="i-carbon-power" />{{ t("graph.action.stopSession") }}</button>
    </section>
  </div>
</template>

<script setup>
import { computed } from "vue"

import SiteChip from "@/features/cluster/SiteChip.vue"
import { groupIcon, groupTitle } from "@/features/graph/graphTheme"
import { shownStatus, statusStyle } from "@/features/session/model/creatureStatus"
import { sessionStopRequest } from "@/features/graph/details/deleteRequests"
import { useStatusText } from "@/features/graph/useStatusText"
import { useI18n } from "@/platform/i18n/i18n"

const props = defineProps({
  view: { type: Object, required: true },
  actions: { type: Object, required: true },
  group: { type: Object, required: true },
})
const emit = defineEmits(["confirm"])

const { t } = useI18n()
const statusText = useStatusText()

const session = computed(() => (props.group.kind === "session" ? props.view.model.sessions.find((s) => s.id === props.group.key) || null : null))

function stop() {
  const request = sessionStopRequest(props.view, props.actions, t, session.value)
  if (request) emit("confirm", request)
}
const members = computed(() => props.group.creatureIds.map((id) => props.view.index.get(id)?.item).filter(Boolean))
</script>
