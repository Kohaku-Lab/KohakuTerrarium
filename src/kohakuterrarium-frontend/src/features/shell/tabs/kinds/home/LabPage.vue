<template>
  <LabTouch v-if="isCompact" :bench="bench" :recent="recent" :actions="actions" @new="openNew">
    <template #projects><RailProjects /></template>
  </LabTouch>
  <LabDesktop v-else :bench="bench" :recent="recent" :actions="actions" @new="openNew" />
  <NewSession v-if="start" :key="start.key" :mode="start.kind" :initial-config="start.configPath" :initial-pwd="start.pwd" :initial-node="start.node" :begin="start.begin" @close="start = null" @started="started" />
</template>

<script setup>
import { onBeforeUnmount, ref } from "vue"

import { useLabBench } from "@/features/lab/composables/useLabBench"
import { useRecentSessions } from "@/features/lab/composables/useRecentSessions"
import { useSessionActions } from "@/features/lab/composables/useSessionActions"
import { useRoomsStore } from "@/state/rooms/rooms"
import NewSession from "@/features/newSession/NewSession.vue"
import { firstBegun } from "@/features/setup/sessions"
import { LabDesktop } from "@/features/shell/macro/lazyParts"
import { LabTouch, RailProjects } from "@/features/shell/touch/lazyParts"
import { useDensity } from "@/platform/device/useDensity"

/**
 * The lab, the home tab: every running session and the latest saved ones on
 * one screen (LabDesktop), or as rows on a phone (LabTouch). Owns the live
 * feed, the recent list and the New session dialog both layouts open, with a
 * quick start's config or a project's folder already chosen when one was picked.
 */
const { isCompact } = useDensity()
const bench = useLabBench()
const recent = useRecentSessions(bench.runningKey)
const actions = useSessionActions()
onBeforeUnmount(useRoomsStore().watch())
const start = ref(null)
let opened = 0

function openNew(quick) {
  opened += 1
  start.value = { key: opened, kind: quick?.kind || "creature", configPath: quick?.configPath || "", pwd: quick?.pwd || "", node: quick?.node || "_host", begin: quick?.begin || null }
}

const started = ({ id }) => start.value?.begin && firstBegun(id, start.value.begin)
</script>
