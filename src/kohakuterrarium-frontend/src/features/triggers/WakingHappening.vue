<template>
  <template v-if="kind">
    <KInput class="!w-44" :model-value="rule.which || ''" :placeholder="t(`raise.on.any.${kind}`)" :aria-label="t(`raise.on.name.${kind}`)" :list="listId" maxlength="100" data-test="raise-tag" @update:model-value="put({ which: $event })" />
    <datalist :id="listId">
      <option v-for="name in names[kind]" :key="name" :value="name" />
    </datalist>
  </template>
  <KSelect :model-value="rule.between ? 'some' : 'any'" :options="hours" :aria-label="t('raise.on.hours')" data-test="raise-happening-hours" @update:model-value="put({ between: $event === 'some' ? EVENING : null })" />
  <span v-if="rule.between" class="flex items-center gap-1.5 kt-text-body text-warm-600 dark:text-warm-300"> <KInput v-for="at in [0, 1]" :key="at" class="!w-32" :class="{ 'order-2': at }" type="time" required :aria-label="t(at ? 'raise.on.until' : 'raise.on.from')" :model-value="rule.between[at]" :data-test="`raise-happening-${at ? 'until' : 'from'}`" @update:model-value="setHour(at, $event)" /><span class="order-1" aria-hidden="true">–</span> </span>
  <p class="order-last basis-full m-0 kt-text-caption text-warm-500" data-test="raise-happening-from">{{ t("raise.on.fromApp") }}</p>
</template>

<script setup>
import { computed, onMounted, ref, useId } from "vue"

import KInput from "@/design/form/KInput.vue"
import KSelect from "@/design/form/KSelect.vue"
import { EVENING, NAMED, knownNames } from "@/features/triggers/happenings"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/studioTexts"

/** Which tag or place it is and at which time of day it counts, as the fields of a row that wraps. */
const props = defineProps({ rule: { type: Object, required: true } })
const emit = defineEmits(["update"])

const { t } = useI18n()
const listId = useId()
const names = ref({})
/** What its name is that of; undefined for what has none. */
const kind = computed(() => NAMED[props.rule.what])
const hours = computed(() => ["any", "some"].map((value) => ({ value, label: t(`raise.on.${value}`) })))

/** Give the rule `values`; one that is empty goes. */
function put(values) {
  const next = Object.entries({ ...props.rule, ...values })
  emit("update", Object.fromEntries(next.filter(([, value]) => value?.length)))
}

const setHour = (at, typed) => typed && put({ between: props.rule.between.map((time, i) => (i === at ? typed : time)) })

onMounted(async () => {
  // Without them the name is typed.
  names.value = await knownNames().catch(() => ({}))
})
</script>
