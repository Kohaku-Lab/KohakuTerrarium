<template>
  <DesktopBackendBanner :tells-only="tellsOnly" />
  <ServerSilentBar :tells-only="tellsOnly" />
</template>

<script setup>
import DesktopBackendBanner from "@/features/shell/desktop/DesktopBackendBanner.vue"
import ServerSilentBar from "@/features/shell/macro/ServerSilentBar.vue"

/**
 * What every window says while its server is started again, stopped, silent or lets it in no more.
 * `tellsOnly`: for a window that may not start the backend; the main window does that.
 */
defineProps({ tellsOnly: { type: Boolean, default: false } })
</script>
