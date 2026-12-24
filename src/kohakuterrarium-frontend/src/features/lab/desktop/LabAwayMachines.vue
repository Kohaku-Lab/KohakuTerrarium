<template>
  <section v-if="machines.length" class="shrink-0 flex flex-col gap-2" data-test="lab-away">
    <h2 class="flex items-center gap-1.5 kt-text-micro font-semibold uppercase tracking-wider text-warm-500">
      {{ t("machine.awayTitle") }}<span class="font-mono font-normal tracking-normal text-warm-400">{{ machines.length }}</span>
    </h2>
    <div class="grid content-start items-start gap-3 grid-cols-[repeat(auto-fill,minmax(min(100%,280px),1fr))]">
      <article v-for="machine in machines" :key="machine.nodeId" class="kt-v2-card !shadow-none !border-dashed overflow-hidden" :data-test="`lab-away-${machine.nodeId}`">
        <header class="flex items-center gap-2 px-3.5 py-2.5">
          <span class="i-carbon-cloud-offline shrink-0 text-warm-500" />
          <span class="min-w-0 truncate kt-text-body font-medium text-warm-800 dark:text-warm-100" :title="machine.nodeId">{{ machine.nodeId }}</span>
          <span class="ml-auto shrink-0 kt-text-caption text-warm-500" data-test="lab-away-since">{{ awayShort(machine) }}</span>
        </header>
        <p v-if="!machine.sessions.length" class="kt-v2-line m-0 border-t px-3.5 py-2 kt-text-caption text-warm-500">{{ t("machine.noSessions") }}</p>
        <button v-for="session in machine.sessions" :key="session.id" type="button" class="kt-v2-line w-full flex items-center gap-2 px-3.5 py-2 border-x-0 border-b-0 border-t bg-transparent text-left kt-text-body text-warm-700 dark:text-warm-200 hover:bg-warm-200/50 dark:hover:bg-warm-700/40" :title="session.name" :data-test="`lab-away-session-${session.id}`" @click="openSession(session)">
          <span class="min-w-0 flex-1 truncate">{{ session.name }}</span>
          <span v-if="session.stopping" class="shrink-0 kt-text-caption text-warm-500" data-test="lab-away-stops">{{ sessionLine(session.stopping) }}</span>
          <span class="shrink-0 i-carbon-chevron-right text-warm-400" />
        </button>
      </article>
    </div>
  </section>
</template>

<script setup>
import { computed } from "vue"

import { useMachineTexts } from "@/features/cluster/away/useMachineTexts"
import { useAwayMachines } from "@/features/lab/composables/useAwayMachines"
import { useI18n } from "@/platform/i18n/i18n"

/** The machines that were connected and are not now, each with its sessions; a session opens its tab. */
const props = defineProps({ rows: { type: Array, default: () => [] } })

const { t } = useI18n()
const { awayShort, sessionLine } = useMachineTexts()
const { machines, openSession } = useAwayMachines(computed(() => props.rows))
</script>
