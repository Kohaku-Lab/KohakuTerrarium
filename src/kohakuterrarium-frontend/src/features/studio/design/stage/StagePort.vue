<template>
  <component :is="still ? 'div' : 'button'" :type="still ? undefined : 'button'" class="st-port" :class="{ 'is-on': on, 'is-wrong': wrong }" :title="title || undefined">
    <span :class="icon" class="shrink-0 st-mute kt-text-title" aria-hidden="true" />
    <span class="flex-1">
      <span class="block kt-text-body [overflow-wrap:anywhere]" :class="code ? 'truncate font-mono font-medium' : 'line-clamp-2 font-semibold'">{{ name }}</span>
      <span v-if="about" class="block st-mute kt-text-caption line-clamp-2 [overflow-wrap:anywhere]">{{ about }}</span>
    </span>
    <slot />
  </component>
</template>

<script setup>
/** One thing that goes into the middle of a stage or comes out of it. */
defineProps({
  icon: { type: String, required: true },
  name: { type: String, required: true },
  about: { type: String, default: "" },
  title: { type: String, default: "" },
  /** The name is one of code. */
  code: { type: Boolean, default: false },
  /** Something goes through it now. */
  on: { type: Boolean, default: false },
  /** What goes through it is a fault. */
  wrong: { type: Boolean, default: false },
  /** There is nothing to open. */
  still: { type: Boolean, default: false },
})
</script>
