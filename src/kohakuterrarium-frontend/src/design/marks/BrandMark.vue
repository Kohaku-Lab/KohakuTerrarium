<template>
  <img v-if="isShown" :src="large" :srcset="`${small} 28w, ${middle} 56w, ${large} 168w`" :sizes="`${size}px`" :width="size" :height="size" alt="KohakuTerrarium" data-kt-decor class="shrink-0" @error="isShown = false" />
  <span v-else class="block shrink-0 rounded-[22.5%] bg-sapphire-shadow" :style="{ width: `${size}px`, height: `${size}px` }" />
</template>

<script setup>
import { ref } from "vue"

import small from "@/design/marks/kt-mark-28.webp"
import middle from "@/design/marks/kt-mark-56.webp"
import large from "@/design/marks/kt-mark-168.webp"

/** The mark of KT, the icon of the app; a plain tile stands in for a picture that does not load. */
defineProps({ size: { type: Number, default: 28 } })
const isShown = ref(true)
</script>
