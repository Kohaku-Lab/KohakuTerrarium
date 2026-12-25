<template>
  <button type="button" class="kt-row-button" />
</template>

<script setup>
/**
 * Makes a row that also holds controls of its own a button: it lies over the
 * whole positioned row, is what the keys and a screen reader reach (name it with
 * `aria-label`), and lets the pointer through. Its press is a `click` that rises to the row.
 */
</script>

<style scoped>
.kt-row-button {
  position: absolute;
  inset: 0;
  margin: 0;
  padding: 0;
  border: 0;
  border-radius: inherit;
  background: none;
  pointer-events: none;
}
.kt-row-button:focus-visible {
  outline: 2px solid var(--kg-mark-iolite);
  outline-offset: -2px;
}
</style>
