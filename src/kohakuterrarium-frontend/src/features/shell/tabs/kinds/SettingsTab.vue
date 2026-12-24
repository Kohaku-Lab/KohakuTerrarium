<template>
  <SettingsPage :key="hostRevision" :section="tab.section || ''" :section-request="tab.sectionRequest || 0" @section-applied="tabs.acknowledgeSettingsSection(tab.id, $event)">
    <template #face="{ entry }"><GemFace :look="entry.look" :state="entry.gem" :size="20" class="-mx-0.5" /></template>
  </SettingsPage>
</template>

<script setup>
import { ref, watch } from "vue"
import GemFace from "@/features/gems/face/GemFace.vue"
import SettingsPage from "@/features/settings/SettingsPage.vue"
import { useHostsStore } from "@/platform/hosts/hosts"
import { invalidateProviderModels } from "@/platform/api/providerModels"
import { useTabsStore } from "@/features/shell/tabs/store/tabs"

defineProps({ tab: { type: Object, required: true } })
const tabs = useTabsStore()
const hosts = useHostsStore()
const hostRevision = ref(0)
// Restart the inventory, editors and dialogs together when their request destination changes.
watch(
  [() => hosts.activeHostId, () => hosts.activeBaseURL, () => hosts.activeUserToken],
  () => {
    hostRevision.value++
    invalidateProviderModels()
  },
  { flush: "sync" },
)
</script>
