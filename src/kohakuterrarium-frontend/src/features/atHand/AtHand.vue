<template>
  <ToWhom v-if="looking" :given="looking" @close="looking = null" />
</template>

<script setup>
import { defineAsyncComponent } from "vue"

import { useAtHand } from "@/features/atHand/useAtHand"
import { looking } from "@/features/atHand/wanted"

const ToWhom = defineAsyncComponent(() => import("@/features/atHand/ToWhom.vue"))

/** What the app of a phone and the page have with each other; it shows only the choice of a conversation. */
useAtHand()
</script>
