<template>
  <span class="block min-w-0 truncate text-left" dir="rtl" :title="signsShown(title || path)"
    ><bdi dir="ltr">{{ signsShown(path) }}</bdi></span
  >
</template>

<script setup>
import { signsShown } from "@/design/format/signs"

/** A path in one line; without room for all of it, its beginning is cut and its end stays. */
defineProps({
  path: { type: String, default: "" },
  // What a pointer that rests on it is told; the path without it.
  title: { type: String, default: "" },
})
</script>
