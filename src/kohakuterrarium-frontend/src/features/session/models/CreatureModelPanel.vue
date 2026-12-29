<template>
  <ModelSwitcherShared v-model:open="open" bare />
</template>

<script setup>
import ModelSwitcherShared from "@/features/models/switcher/ModelSwitcherShared.vue"
import { bindModelPanel } from "@/features/session/models/bindModelPanel"

/** The model panel of the creature whose conversation `tab` is, for a page that shows its model itself. */
const props = defineProps({ tab: { type: String, required: true } })
const open = defineModel("open", { type: Boolean, default: false })

bindModelPanel({ tab: () => props.tab })
</script>
