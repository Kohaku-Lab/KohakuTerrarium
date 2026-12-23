<template>
  <UpdateProgressWindow v-if="used" />
</template>

<script setup>
import { useOnce } from "@/composables/useOnce"
import { useUpdateProgressStore } from "@/stores/updateProgress"
import { lazyView } from "@/utils/lazyView"

/** The window of a software update, over whatever page is open. It loads with the first update. */
const UpdateProgressWindow = lazyView(() => import("@/components/chrome/update/UpdateProgressWindow.vue"), { prefetch: false })

const progress = useUpdateProgressStore()
const used = useOnce(() => progress.open)
</script>
