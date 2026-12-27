<template>
  <component :is="i % 2 ? 'code' : 'span'" v-for="(piece, i) in text.split('`')" :key="i">{{ piece }}</component>
</template>

<script setup>
/** A sentence of the server, whose commands stand between backticks. */
defineProps({ text: { type: String, required: true } })
</script>
