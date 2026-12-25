<template>
  <div class="relative overflow-hidden bg-gradient-to-br from-amber via-iolite-light to-iolite">
    <img v-if="showImg" :src="iconSrc" alt="Kohaku" data-kt-decor class="absolute inset-0 w-full h-full object-cover" @error="showImg = false" />
  </div>
</template>

<script setup>
import { ref } from "vue"

import iconSrc from "@/features/shell/macro/kohaku-icon.webp"

/** The mark of KT; its colours stand in for a picture that does not load. */
const showImg = ref(true)
</script>
