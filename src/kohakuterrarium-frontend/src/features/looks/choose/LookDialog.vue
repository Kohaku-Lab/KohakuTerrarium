<template>
  <AppSheet v-if="isCompact" :title="title" test-id="look-dialog" body-class="p-3" @close="$emit('close')" @back="$emit('close')">
    <p v-if="fault" :class="FAULT" role="alert">{{ fault }}</p>
    <LookChoice v-model="chosen" :random="random" />
  </AppSheet>
  <Teleport v-else to="body">
    <ModalShell class="kt-v2" :title="title" data-test="look-dialog" @close="$emit('close')">
      <p v-if="fault" :class="FAULT" role="alert">{{ fault }}</p>
      <LookChoice v-model="chosen" :random="random" />
    </ModalShell>
  </Teleport>
</template>

<script setup>
import { computed } from "vue"

import ModalShell from "@/design/ModalShell.vue"
import AppSheet from "@/design/sheet/AppSheet.vue"
import LookChoice from "@/features/looks/choose/LookChoice.vue"
import { useDensity } from "@/platform/device/useDensity"
import { useI18n } from "@/platform/i18n/i18n"

/** Asks which look somebody called `name` gets; a click on one is the answer. */
const props = defineProps({
  look: { type: String, default: "" },
  name: { type: String, default: "" },
  random: { type: Boolean, default: false },
  fault: { type: String, default: "" },
})
const emit = defineEmits(["pick", "close"])

const FAULT = "m-0 mb-3 kt-text-body text-coral-shadow dark:text-coral-light break-words"
const { t } = useI18n()
const { isCompact } = useDensity()
const title = computed(() => [t("looks.change"), props.name].filter(Boolean).join(" · "))
const chosen = computed({ get: () => props.look, set: (look) => emit("pick", look) })
</script>
