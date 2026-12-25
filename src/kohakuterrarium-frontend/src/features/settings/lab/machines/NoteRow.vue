<template>
  <tr class="border-b border-warm-100 dark:border-warm-800">
    <td colspan="5" class="px-3 pb-2 kt-text-caption text-warm-500">
      <div class="note"><slot /></div>
    </td>
  </tr>
</template>

<script setup>
/** A line under the row of a machine in the table of machines. */
</script>

<style scoped>
/* Stays in view when the table is wider than its container and scrolls. */
.note {
  position: sticky;
  left: 0.75rem;
  width: fit-content;
  max-width: calc(100cqw - 1.5rem);
}
</style>
