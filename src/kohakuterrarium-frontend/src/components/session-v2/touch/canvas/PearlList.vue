<template>
  <div class="overflow-y-auto overscroll-contain pb-4" data-test="pearl-list">
    <p v-if="!canvas.entries.value.length" class="px-4 py-6 text-sm text-warm-600 dark:text-warm-400">{{ t("pearl.empty") }}. {{ t("pearl.emptyHint") }}</p>
    <CanvasLists v-else kind="entries" :entries="canvas.entries.value" @entry="(entry) => canvas.show(entry.key)" @remove="(entry) => canvas.locals.dismissArtifact(entry.local.id)" />
  </div>
</template>

<script setup>
import { useSessionCanvas } from "@/components/session-v2/model/canvas/sessionCanvas"
import CanvasLists from "@/components/session-v2/side/canvas/CanvasLists.vue"
import { useI18n } from "@/utils/i18n"

/** What is on the session's canvas, as rows; one opens on its page. */
const canvas = useSessionCanvas()
const { t } = useI18n()
</script>
