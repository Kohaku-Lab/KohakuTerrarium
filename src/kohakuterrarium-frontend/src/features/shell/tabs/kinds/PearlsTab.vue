<template>
  <PearlsPage>
    <template #aside><LessonEntry id="canvas" /></template>
  </PearlsPage>
</template>

<script setup>
/** The page of all pearls, with the lesson about them. */
import PearlsPage from "@/features/canvas/everywhere/PearlsPage.vue"
import LessonEntry from "@/features/pointing/lessons/LessonEntry.vue"
import { useLesson } from "@/features/pointing/lessons/useLesson"

useLesson("canvas")
</script>
