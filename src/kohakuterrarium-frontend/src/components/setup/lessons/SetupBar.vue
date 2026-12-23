<template>
  <LessonBar v-if="kind === 'lesson'" :instance="instance" />
  <DemoMark v-else-if="kind === 'demo'" />
  <FirstAnswer v-else />
</template>

<script setup>
import DemoMark from "@/components/setup/lessons/DemoMark.vue"
import FirstAnswer from "@/components/setup/lessons/FirstAnswer.vue"
import LessonBar from "@/components/setup/lessons/LessonBar.vue"

/** What setup puts over a session: a `lesson`, the mark of a `demo`, or for the `first` session nothing to see. */
defineProps({
  kind: { type: String, required: true },
  instance: { type: Object, required: true },
})
</script>
