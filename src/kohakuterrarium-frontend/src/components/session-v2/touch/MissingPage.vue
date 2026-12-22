<template>
  <TouchPage test-id="missing-page" @back="ctx.closeSide()"><MissingPart /></TouchPage>
</template>

<script setup>
import MissingPart from "@/components/chrome/update/MissingPart.vue"
import { useSessionV2 } from "@/components/session-v2/model/sessionContext"
import TouchPage from "@/components/shell/touch/TouchPage.vue"

/** Stands in for a whole page of the session that could not load. */
defineOptions({ inheritAttrs: false })

const ctx = useSessionV2()
</script>
