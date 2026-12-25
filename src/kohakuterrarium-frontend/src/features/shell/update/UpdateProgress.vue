<template>
  <UpdateProgressWindow v-if="used" />
</template>

<script setup>
import { watch } from "vue"

import { useOnce } from "@/design/dom/useOnce"
import { useUpdateProgressStore } from "@/features/shell/update/store/updateProgress"
import { pageIsOld } from "@/platform/pageVersion/pageVersion"
import { lazyView } from "@/platform/pageVersion/lazyView"

/** The window of a software update, over whatever page is open. It loads with the first update. */
const UpdateProgressWindow = lazyView(() => import("@/features/shell/update/UpdateProgressWindow.vue"), { prefetch: false })

const progress = useUpdateProgressStore()
const used = useOnce(() => progress.open)

/** Once the new KT answers, nobody has to start it again: the bar over the page says how to go on. */
watch(pageIsOld, (old) => {
  if (old && progress.status === "ok") progress.open = false
})
</script>
