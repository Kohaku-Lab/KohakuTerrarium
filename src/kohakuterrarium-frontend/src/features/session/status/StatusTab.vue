<template>
  <div class="kt-v2-canvas kt-pane h-full overflow-y-auto" data-test="v2-status-tab">
    <div class="max-w-6xl mx-auto px-6 py-5 tight:px-4 tight:py-3 flex flex-col gap-4 tight:gap-3">
      <div class="grid grid-cols-3 narrow:grid-cols-1 gap-4">
        <SessionCard />
        <UsageCard />
        <HealthCard />
      </div>
      <AgentsTable />
      <div class="grid grid-cols-1 xl:grid-cols-2 gap-4 items-start">
        <ChannelsTable />
        <DrivesTable />
      </div>
      <JobsTable />
      <CompactionsTable />
    </div>
  </div>
</template>

<script setup>
import AgentsTable from "@/features/session/status/AgentsTable.vue"
import ChannelsTable from "@/features/session/status/ChannelsTable.vue"
import CompactionsTable from "@/features/session/status/CompactionsTable.vue"
import DrivesTable from "@/features/session/status/DrivesTable.vue"
import HealthCard from "@/features/session/status/HealthCard.vue"
import JobsTable from "@/features/session/status/JobsTable.vue"
import SessionCard from "@/features/session/status/SessionCard.vue"
import UsageCard from "@/features/session/status/UsageCard.vue"

/** The v2 Status tab: one whole page of everything about the session — cards, then agents, channels, drives, jobs and compactions. */
</script>
