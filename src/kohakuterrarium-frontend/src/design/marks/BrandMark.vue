<template>
  <div class="relative overflow-hidden bg-sapphire-shadow">
    <img v-if="showImg" :src="iconSrc" alt="KohakuTerrarium" data-kt-decor class="absolute inset-0 w-full h-full object-cover" @error="showImg = false" />
  </div>
</template>

<script setup>
import { ref } from "vue"

import iconSrc from "@/features/shell/macro/kt-face.webp"

/** The mark of KT: the face of its own look; its colour stands in for a picture that does not load. */
const showImg = ref(true)
</script>
