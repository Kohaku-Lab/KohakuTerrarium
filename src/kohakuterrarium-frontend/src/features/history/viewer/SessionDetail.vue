<template>
  <div class="h-full min-h-0 overflow-hidden">
    <!-- Kept with its results for who comes back from one of them. -->
    <KeepAlive><FindTab v-if="detail.activeTab === 'find'" /></KeepAlive>
    <!-- Kept with the place it was read at, for this session. -->
    <KeepAlive :key="detail.name"><ConvTab v-if="detail.activeTab === 'conv'" /></KeepAlive>
    <OverviewTab v-if="detail.activeTab === 'overview'" />
    <TraceTab v-else-if="detail.activeTab === 'trace'" />
    <CostTab v-else-if="detail.activeTab === 'cost'" />
    <DiffTab v-else-if="detail.activeTab === 'diff'" />
    <DrivesTab v-else-if="detail.activeTab === 'drives'" />
  </div>
</template>

<script setup>
import ConvTab from "@/features/history/viewer/tabs/ConvTab.vue"
import CostTab from "@/features/history/viewer/tabs/CostTab.vue"
import DiffTab from "@/features/history/viewer/tabs/DiffTab.vue"
import DrivesTab from "@/features/history/viewer/tabs/DrivesTab.vue"
import FindTab from "@/features/history/viewer/tabs/FindTab.vue"
import OverviewTab from "@/features/history/viewer/tabs/OverviewTab.vue"
import TraceTab from "@/features/history/viewer/tabs/TraceTab.vue"
import { useSessionDetailStore } from "@/features/history/store/sessionDetail"

const detail = useSessionDetailStore()
</script>
