<template>
  <DeviceRequestDialog v-if="remote.self.at_computer && remote.status?.request && remote.status.request.id !== remote.postponed" :request="remote.status.request" />
</template>

<script setup>
import { onBeforeUnmount } from "vue"

import { useRemoteAccessStore } from "@/stores/remoteAccess"
import { lazyView } from "@/utils/lazyView"

/** Follows the switch while the app runs and asks about a device on whatever page is open at the computer. */
const remote = useRemoteAccessStore()

const DeviceRequestDialog = lazyView(() => import("@/components/settings/remote/DeviceRequestDialog.vue"), { prefetch: () => remote.self.can_manage && remote.self.at_computer })

remote.start()
onBeforeUnmount(() => remote.stop())
</script>
