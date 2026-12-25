<template>
  <dl class="flex flex-col gap-1.5">
    <div v-for="line in lines" :key="line.what" :data-gap="line.what">
      <dt class="inline font-medium">{{ line.label }}</dt>
      <dd class="inline ml-1.5">
        {{ line.doc }}
        <span v-if="line.names" class="font-mono break-words">{{ line.names }}</span>
        <button v-if="line.way" type="button" class="ml-1.5 text-iolite hover:underline" data-action="gap-way" @click="line.way.go">{{ line.way.label }}</button>
      </dd>
    </div>
  </dl>
</template>

<script setup>
/** Lines of a name and what is said of it, each with the names it is about and `way`, what can be done. */
defineProps({ lines: { type: Array, required: true } })
</script>
