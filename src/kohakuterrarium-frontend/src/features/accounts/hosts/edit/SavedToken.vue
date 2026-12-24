<template>
  <section :data-test="`${testId}-row`">
    <TokenField v-if="changing" :label="label" :hint="hint" :command="command" :own-home="ownHome" :action="t('common.save')" :test="save" :test-id="testId">
      <template #actions
        ><button type="button" :class="SECONDARY" @click="changing = false">{{ t("common.cancel") }}</button></template
      >
    </TokenField>
    <template v-else>
      <h3 :class="[LABEL, 'm-0! mb-1.5!']">{{ label }}</h3>
      <div class="flex items-center gap-2">
        <span class="flex-1 min-w-0 kt-text-body" :class="saved && wrong ? 'text-coral-shadow dark:text-coral-light' : 'text-warm-500'">{{ state }}</span>
        <button v-if="saved" type="button" :class="LINK" :data-test="`${testId}-forget`" @click="$emit('forget')">{{ t("hosts.token.forget") }}</button>
        <button type="button" :class="SECONDARY" :data-test="`${testId}-change`" @click="changing = true">{{ t(saved ? "hosts.token.change" : "hosts.token.enter") }}</button>
      </div>
    </template>
  </section>
</template>

<script setup>
import { computed, ref } from "vue"

import { LABEL, LINK, SECONDARY } from "@/features/accounts/hosts/fields/styles"
import TokenField from "@/features/accounts/hosts/fields/TokenField.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** A secret kept on this device: whether there is one, never what it is, and a field to change it. */
const props = defineProps({
  label: { type: String, required: true },
  hint: { type: String, default: "" },
  command: { type: String, default: "" },
  ownHome: { type: Boolean, default: false },
  saved: { type: Boolean, default: false },
  wrong: { type: Boolean, default: false },
  test: { type: Function, required: true },
  testId: { type: String, required: true },
})
defineEmits(["forget"])

const { t } = useI18n()
const changing = ref(false)
const state = computed(() => {
  if (!props.saved) return t("hosts.token.none")
  return t(props.wrong ? "hosts.token.savedWrong" : "hosts.token.saved")
})

async function save(token) {
  const problem = await props.test(token)
  if (!problem) changing.value = false
  return problem
}
</script>
