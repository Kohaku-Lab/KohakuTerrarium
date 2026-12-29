<template>
  <ModelSwitcherShared v-model:open="open" :bare="bare" />
</template>

<script setup>
import { useSettingPicker } from "@/features/models/choice/settingContext"
import ModelSwitcherShared from "@/features/models/switcher/ModelSwitcherShared.vue"

/** A setting that is a model, chosen with the usual model picker. `save(value)` keeps it and answers the value it kept. */
const props = defineProps({
  value: { type: String, default: "" },
  save: { type: Function, required: true },
  none: { type: String, default: "" }, // what is shown without a model
  disabled: { type: Boolean, default: false },
  context: Boolean, // the length of the context is part of the choice
  creature: { type: Object, default: null }, // the running creature it is for, as `useSettingPicker` takes it
  bare: Boolean, // without its button: the caller shows one and opens the panel with `open`
})
const open = defineModel("open", { type: Boolean, default: false })

useSettingPicker({
  value: () => props.value,
  save: (selector) => props.save(selector),
  none: () => props.none,
  disabled: () => props.disabled,
  context: props.context,
  creature: () => props.creature,
})
</script>
