<template>
  <PointLayer v-if="step" />
</template>

<script setup>
import { useOpenPage } from "@/features/pointing/openPage"
import { step } from "@/features/pointing/pointing"
import { lazyView } from "@/platform/pageVersion/lazyView"

/** The page as the managers of this KT see it, and what one of them points at. */
const PointLayer = lazyView(() => import("@/features/pointing/PointLayer.vue"), { quiet: true })

useOpenPage()
</script>
