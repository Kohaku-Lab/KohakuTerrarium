<template>
  <UpdateProgressWindow v-if="used" />
</template>

<script setup>
import { useOnce } from "@/design/dom/useOnce"
import { useUpdateProgressStore } from "@/features/shell/update/store/updateProgress"
import { lazyView } from "@/platform/pageVersion/lazyView"

/** The window of a software update, over whatever page is open. It loads with the first update. */
const UpdateProgressWindow = lazyView(() => import("@/features/shell/update/UpdateProgressWindow.vue"), { prefetch: false })

const progress = useUpdateProgressStore()
const used = useOnce(() => progress.open)
</script>
