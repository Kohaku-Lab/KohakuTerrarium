<template>
  <div class="h-full min-h-0 overflow-hidden">
    <OverviewTab v-if="detail.activeTab === 'overview'" />
    <TraceTab v-else-if="detail.activeTab === 'trace'" />
    <ConvTab v-else-if="detail.activeTab === 'conv'" />
    <CostTab v-else-if="detail.activeTab === 'cost'" />
    <FindTab v-else-if="detail.activeTab === 'find'" />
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
