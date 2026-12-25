<template>
  <form class="flex flex-col gap-3" @submit.prevent="send">
    <div data-control="setup.value:address">
      <label :class="LABEL" :for="`${id}-address`">{{ t("setup.value.address") }}</label>
      <input :id="`${id}-address`" ref="field" v-model="address" type="text" inputmode="url" :class="INPUT" v-bind="PLAIN" placeholder="https://api.example.com/v1" data-test="setup-value-address" />
    </div>
    <div v-if="apis" data-control="setup.api">
      <label :class="LABEL" :for="`${id}-api`">{{ apis.title }}</label>
      <select :id="`${id}-api`" v-model="api" :class="INPUT" data-test="setup-value-api">
        <option v-for="option in apis.options" :key="option.id" :value="option.id">{{ option.title }}</option>
      </select>
    </div>
    <div data-control="setup.value:key">
      <label :class="LABEL" :for="`${id}-key`">{{ t("setup.value.key") }}</label>
      <input :id="`${id}-key`" v-model="key" :class="INPUT" v-bind="{ ...PLAIN, ...secretField() }" :aria-describedby="`${id}-hint`" data-test="setup-value-key" />
      <p :id="`${id}-hint`" :class="HINT" class="!mt-1">{{ t("connect.key.optional") }}</p>
    </div>
    <button type="submit" :class="PRIMARY" class="sm:self-start" :disabled="!address.trim()" data-control="setup.send" data-test="setup-value-send">{{ t("setup.value.send") }}</button>
  </form>
</template>

<script setup>
import { onMounted, ref, useId } from "vue"

import { HINT, INPUT, LABEL, PRIMARY } from "@/features/accounts/hosts/fields/styles"
import { secretField } from "@/features/setup/screen/secret"
import { useI18n } from "@/platform/i18n/i18n"

/**
 * A model server or a provider by its address, the kind of its API and its key.
 * `start` is a request to correct; `send` carries `{value, api, key}`.
 */
const props = defineProps({
  apis: { type: Object, default: null },
  start: { type: Object, default: null },
})
const emit = defineEmits(["send"])

const PLAIN = { autocomplete: "off", autocapitalize: "off", spellcheck: "false" }

const { t } = useI18n()
const id = useId()
const field = ref(null)
const address = ref(props.start?.base_url || "")
const api = ref(props.start?.api || "")
const key = ref(props.start?.key || "")

function send() {
  if (address.value.trim()) emit("send", { value: address.value.trim(), api: api.value, key: key.value.trim() })
}
onMounted(() => field.value?.focus())
</script>
