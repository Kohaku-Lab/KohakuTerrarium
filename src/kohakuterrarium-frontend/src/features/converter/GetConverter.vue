<template>
  <span class="flex flex-wrap items-center gap-x-2 gap-y-1" data-test="get-converter">
    <span v-if="!auth.mayChangeHost">{{ t("converter.ask") }}</span>
    <template v-else>
      <span v-if="text" :class="isFault ? 'text-coral-shadow dark:text-coral-light' : ''" :role="isFault ? 'alert' : 'status'">{{ text }}</span>
      <slot v-if="ready" name="ready" />
      <KButton v-else-if="!going && !notHere" size="sm" variant="primary" :disabled="state.busy" data-action="get-converter" @click="converter.setUp(node)">{{ isFault ? t("converter.goOn") : t("converter.get", { size }) }}</KButton>
    </template>
  </span>
</template>

<script setup>
import { computed, onMounted } from "vue"

import KButton from "@/design/ActionButton.vue"
import { progressText, useConverterStore } from "@/features/converter/converterStore"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/** One press that downloads what opens sounds and videos to `node`; `ready` is shown once it is there. */
const props = defineProps({ node: { type: String, default: "" }, sizeMb: { type: Number, default: 0 } })

const { t } = useI18n()
const auth = useAuthStore()
const converter = useConverterStore()

const state = computed(() => converter.of(props.node))
const value = computed(() => state.value.value || {})
const size = computed(() => value.value.size_mb || props.sizeMb)
const ready = computed(() => value.value.status === "ready")
const going = computed(() => value.value.status === "setting_up")
const notHere = computed(() => (value.value.status ? value.value.status === "not_here" : !props.sizeMb))
const isFault = computed(() => !ready.value && !going.value && Boolean(state.value.error || value.value.fault))
const text = computed(() => {
  if (ready.value) return t("converter.done")
  if (going.value) return progressText(value.value, t)
  if (state.value.error) return state.value.error
  if (value.value.fault) return t("converter.failed", { detail: value.value.fault })
  return notHere.value ? t("converter.notHere") : ""
})

onMounted(() => {
  if (auth.mayChangeHost && !state.value.value) converter.look(props.node)
})
</script>
