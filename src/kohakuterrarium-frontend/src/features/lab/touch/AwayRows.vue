<template>
  <template v-for="machine in machines" :key="machine.nodeId">
    <LabCap :title="machine.nodeId" class="!normal-case" :data-test="`lab-away-${machine.nodeId}`"
      ><span class="font-normal tracking-normal text-warm-500" data-test="lab-away-since">{{ awayShort(machine) }}</span></LabCap
    >
    <p v-if="!machine.sessions.length" class="kt-v2-line m-0 px-4 pb-3 border-b text-[13px] text-warm-500">{{ t("machine.noSessions") }}</p>
    <button v-for="session in machine.sessions" :key="session.id" type="button" class="kt-v2-line w-full min-h-14 flex items-center gap-3 px-4 py-2 border-x-0 border-t-0 border-b bg-transparent text-left active:bg-warm-200/60 dark:active:bg-warm-800" :data-test="`lab-away-session-${session.id}`" @click="openSession(session)">
      <span class="i-carbon-cloud-offline shrink-0 text-lg text-warm-500" />
      <span class="flex-1 min-w-0">
        <span class="text-[15.5px] leading-[21px] text-warm-800 dark:text-warm-100 line-clamp-2 break-words">{{ session.name }}</span>
        <span class="block text-[13px] leading-[18px] text-warm-600 dark:text-warm-400">{{ sessionLine(session.stopping) }}</span>
      </span>
      <span class="shrink-0 i-carbon-chevron-right text-warm-400" />
    </button>
  </template>
</template>

<script setup>
import { computed } from "vue"

import { useMachineTexts } from "@/features/cluster/away/useMachineTexts"
import { useAwayMachines } from "@/features/lab/composables/useAwayMachines"
import LabCap from "@/features/lab/touch/LabCap.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** The machines that are away as groups of rows, each with its sessions; a session opens its tab. */
const props = defineProps({ rows: { type: Array, default: () => [] } })

const { t } = useI18n()
const { awayShort, sessionLine } = useMachineTexts()
const { machines, openSession } = useAwayMachines(computed(() => props.rows))
</script>
