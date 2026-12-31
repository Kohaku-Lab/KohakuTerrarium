<template>
  <div class="h-full relative">
    <div v-if="isWaiting" class="absolute inset-0"><slot name="waiting" /></div>
    <AppFrame :class="{ 'opacity-0 pointer-events-none': isWaiting }" :html="arriving ? null : html" :arriving="arriving" :title="title" :folder="folder" bridge fill @shown="isSeen = true" @open-file="$emit('openFile', $event)" @folder-gone="$emit('folderGone')" />
  </div>
</template>

<script setup>
import { computed, ref } from "vue"

import AppFrame from "@/features/pageFrame/AppFrame.vue"

/**
 * The page of a file, from its text `html` or while that is still `arriving` (see `beginPage`):
 * until something of it can be seen the slot `waiting` stands in its place. The rest is as for
 * `AppFrame`; another page needs another `key`.
 */
const props = defineProps({
  html: { type: String, default: "" },
  arriving: { type: Object, default: null },
  title: { type: String, default: "" },
  folder: { type: Object, default: null },
})
defineEmits(["openFile", "folderGone"])

const isSeen = ref(false)
const isWaiting = computed(() => !!props.arriving && !isSeen.value)
</script>
