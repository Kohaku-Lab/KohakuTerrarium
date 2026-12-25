<template>
  <form class="kt-v2-card p-3 flex flex-col gap-3" data-test="gem-chat-connect" @submit.prevent="send">
    <Segments v-if="apps.length > 1" :model-value="app.name" :options="apps.map((one) => ({ id: one.name, label: one.title }))" :label="t('gems.chat.title')" test-id="gem-chat-app" @update:model-value="name = $event" />
    <ol class="m-0 pl-5 flex flex-col gap-1 kt-text-body text-warm-700 dark:text-warm-200">
      <li v-for="(step, i) in steps" :key="i"><MarkedText :text="step" /></li>
    </ol>
    <p v-if="app.catches_up === false" class="m-0" :class="HINT" data-test="gem-chat-missed">{{ t("gems.chat.missed", { app: app.title }) }}</p>
    <div class="flex items-center gap-2 max-md:flex-wrap">
      <template v-for="(part, i) in parts" :key="part">
        <SecretInput v-if="i === parts.length - 1" v-model="said[i]" v-bind="field(part, i)" :data-control="i ? undefined : 'chat.token'" />
        <input v-else v-model="said[i]" type="text" autocomplete="off" spellcheck="false" v-bind="field(part, i)" :data-control="i ? undefined : 'chat.token'" />
      </template>
      <button type="submit" class="h-9 px-4 rounded-lg kt-text-body font-medium bg-iolite text-white hover:bg-iolite-shadow disabled:opacity-50" :disabled="!token || busy" data-control="chat.connect" data-test="gem-chat-send">{{ t(busy ? "gems.chat.connecting" : "gems.chat.connect") }}</button>
    </div>
  </form>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import Segments from "@/design/choice/Segments.vue"
import SecretInput from "@/design/settings/SecretInput.vue"
import { HINT } from "@/design/settings/formText"
import MarkedText from "@/features/gems/tell/chat/MarkedText.vue"
import { useI18n } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"

/** Connects a bot: the app, its steps and a field for each part of the token, which is never shown again. */
const props = defineProps({
  apps: { type: Array, required: true },
  // `(app, token)` → whether it was taken.
  connect: { type: Function, required: true },
})
const emit = defineEmits(["done"])

const FIELD = "kt-v2-card kt-v2-b flex-1 min-w-0 h-9 px-3 !rounded-lg border outline-none focus:!border-iolite font-mono kt-text-body text-warm-800 dark:text-warm-100 placeholder:text-warm-500"

const { t } = useI18n()
const locale = useLocaleStore()
const name = ref("")
const said = ref([])
const busy = ref(false)
const app = computed(() => props.apps.find((one) => one.name === name.value) || props.apps[0])
const parts = computed(() => (app.value.token_parts?.length ? app.value.token_parts : [t("gems.chat.token")]))
const field = (part, i) => ({
  class: [FIELD, { "max-md:basis-full": parts.value.length > 1 }],
  placeholder: part,
  "aria-label": part,
  "data-test": i ? `gem-chat-token-${i}` : "gem-chat-token",
})
const token = computed(() =>
  parts.value
    .map((_, i) => (said.value[i] || "").trim())
    .filter(Boolean)
    .join(":"),
)
watch(
  () => app.value.name,
  () => (said.value = []),
)
const steps = computed(() => app.value.steps_i18n?.[locale.locale] || app.value.steps)

async function send() {
  busy.value = true
  const taken = await props.connect(app.value.name, token.value)
  busy.value = false
  if (taken) emit("done")
}
</script>
