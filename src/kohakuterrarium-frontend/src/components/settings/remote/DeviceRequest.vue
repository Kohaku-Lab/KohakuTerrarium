<template>
  <DeviceRequestDialog v-if="remote.status?.request" :request="remote.status.request" />
</template>

<script setup>
import { onBeforeUnmount } from "vue"

import { useRemoteAccessStore } from "@/stores/remoteAccess"
import { lazyView } from "@/utils/lazyView"

/** Follows the switch while the app runs and asks about a device on whatever page is open. */
const remote = useRemoteAccessStore()

const DeviceRequestDialog = lazyView(() => import("@/components/settings/remote/DeviceRequestDialog.vue"), { prefetch: () => remote.self.can_manage })

remote.start()
onBeforeUnmount(() => remote.stop())
</script>
