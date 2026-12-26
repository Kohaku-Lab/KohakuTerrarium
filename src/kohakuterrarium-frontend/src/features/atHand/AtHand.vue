<template>
  <ToWhom v-if="looking" :given="looking" @close="looking = null" />
</template>

<script setup>
import ToWhom from "@/features/atHand/ToWhom.vue"
import { useAtHand } from "@/features/atHand/useAtHand"
import { looking } from "@/features/atHand/wanted"

/** What the app of a phone and the page have with each other; it shows only the choice of a conversation. */
useAtHand()
</script>
