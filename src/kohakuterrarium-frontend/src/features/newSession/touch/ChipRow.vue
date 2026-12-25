<template>
  <section class="pt-3">
    <h3 class="m-0 px-4 pb-1.5 text-xs font-semibold tracking-[0.05em] text-warm-600 dark:text-warm-400">{{ title }}</h3>
    <div class="flex items-center pr-3">
      <ChoiceRow :model-value="picked" :options="chips.map((chip) => ({ id: chip.key, name: chip.label, label: chip.label, icon: chip.icon }))" class="flex-1 min-w-0 pl-4 pr-2" :label="title" :disabled="disabled" :test-id="testId" @update:model-value="pick"
        ><span v-if="!chips.length" class="h-8 flex items-center text-sm text-warm-500">{{ empty }}</span></ChoiceRow
      >
      <button v-if="more" type="button" class="h-11 px-2 shrink-0 rounded-lg text-sm font-medium whitespace-nowrap text-iolite dark:text-iolite-light" :disabled="disabled" :data-test="`${testId}-more`" @click="$emit('more')">{{ more }}</button>
    </div>
  </section>
</template>

<script setup>
import ChoiceRow from "@/design/choice/ChoiceRow.vue"

/** One choice under a title, `{ key, label, icon }`, and `more` as the way to all of them at its end. */
const props = defineProps({
  title: { type: String, required: true },
  chips: { type: Array, required: true },
  picked: { type: String, default: "" },
  more: { type: String, default: "" },
  empty: { type: String, default: "" },
  disabled: { type: Boolean, default: false },
  testId: { type: String, required: true },
})
const emit = defineEmits(["pick", "more"])

const pick = (key) =>
  emit(
    "pick",
    props.chips.find((chip) => chip.key === key),
  )
</script>
