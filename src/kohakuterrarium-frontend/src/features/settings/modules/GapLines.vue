<template>
  <dl class="flex flex-col gap-1.5">
    <div v-for="line in lines" :key="line.what" :data-gap="line.what">
      <dt class="inline font-medium">{{ line.label }}</dt>
      <dd class="inline ml-1.5">
        {{ line.doc }}
        <span v-if="line.names" class="font-mono break-words">{{ line.names }}</span>
      </dd>
    </div>
  </dl>
</template>

<script setup>
/** Lines of a name and what is said of it, each with the names it is about. */
defineProps({ lines: { type: Array, required: true } })
</script>
