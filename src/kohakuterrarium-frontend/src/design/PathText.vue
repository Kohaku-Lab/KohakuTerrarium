<template>
  <span class="block min-w-0 truncate text-left" dir="rtl" :title="path"
    ><bdi dir="ltr">{{ path }}</bdi></span
  >
</template>

<script setup>
/** A path in one line; without room for all of it, its beginning is cut and its end stays. */
defineProps({ path: { type: String, default: "" } })
</script>
