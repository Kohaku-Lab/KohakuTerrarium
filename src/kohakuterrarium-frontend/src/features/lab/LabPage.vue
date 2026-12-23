<template>
  <LabTouch v-if="isCompact" :bench="bench" :recent="recent" :actions="actions" @new="openNew" />
  <LabDesktop v-else :bench="bench" :recent="recent" :actions="actions" @new="openNew" />
  <NewSession v-if="start" :key="start.key" :mode="start.kind" :initial-config="start.configPath" @close="start = null" />
</template>

<script setup>
import { ref } from "vue"

import { useLabBench } from "@/features/lab/composables/useLabBench"
import { useRecentSessions } from "@/features/lab/composables/useRecentSessions"
import { useSessionActions } from "@/features/lab/composables/useSessionActions"
import LabDesktop from "@/features/lab/desktop/LabDesktop.vue"
import NewSession from "@/features/shell/newSession/NewSession.vue"
import { LabTouch } from "@/features/shell/touch/lazyParts"
import { useDensity } from "@/platform/device/useDensity"

/**
 * The lab, the home tab: every running session and the latest saved ones on
 * one screen (LabDesktop), or as rows on a phone (LabTouch). Owns the live
 * feed, the recent list and the New session dialog both layouts open, with a
 * quick start's config already chosen when one was picked.
 */
const { isCompact } = useDensity()
const bench = useLabBench()
const recent = useRecentSessions(bench.runningKey)
const actions = useSessionActions()
const start = ref(null)
let opened = 0

function openNew(quick) {
  opened += 1
  start.value = { key: opened, kind: quick?.kind || "creature", configPath: quick?.configPath || "" }
}
</script>
