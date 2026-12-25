<template>
  <!-- A scanner needs dark on light, in the dark theme too. -->
  <svg :viewBox="`0 0 ${qr.size} ${qr.size}`" class="w-56 h-56 p-3 shrink-0 rounded-lg bg-white" role="img" :aria-label="label" shape-rendering="crispEdges" data-qr>
    <path :d="qr.path" fill="#000" />
  </svg>
</template>

<script setup>
/** A QR code the server drew: `qr` is `{ size, path }`. */
defineProps({ qr: { type: Object, required: true }, label: { type: String, required: true } })
</script>
