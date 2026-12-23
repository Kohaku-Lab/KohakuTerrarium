<template>
  <form class="kt-v2-card p-3 flex flex-col gap-3" data-test="gem-chat-connect" @submit.prevent="send">
    <div v-if="apps.length > 1" class="flex flex-wrap gap-1.5" role="radiogroup" :aria-label="t('gems.chat.title')">
      <button v-for="one in apps" :key="one.name" type="button" role="radio" :aria-checked="one.name === app.name" class="kt-v2-b h-8 px-3 rounded-full border kt-text-body" :class="one.name === app.name ? '!border-iolite text-iolite bg-iolite/6' : 'kt-v2-edge text-warm-700 dark:text-warm-200'" :data-test="`gem-chat-app-${one.name}`" @click="name = one.name">{{ one.title }}</button>
    </div>
    <ol class="m-0 pl-5 flex flex-col gap-1 kt-text-body text-warm-700 dark:text-warm-200">
      <li v-for="(step, i) in steps" :key="i">
        <template v-for="(part, k) in stepParts(step)" :key="k"
          ><a v-if="part.href" :href="part.href" target="_blank" rel="noopener noreferrer" class="text-iolite">{{ part.text }}</a
          ><strong v-else-if="part.bold" class="font-medium">{{ part.text }}</strong
          ><template v-else>{{ part.text }}</template></template
        >
      </li>
    </ol>
    <div class="flex items-center gap-2">
      <input v-model="token" data-control="chat.token" type="password" autocomplete="off" class="kt-v2-card kt-v2-b flex-1 min-w-0 h-9 px-3 !rounded-lg border outline-none focus:!border-iolite font-mono text-[13px] text-warm-800 dark:text-warm-100 placeholder:text-warm-500" :placeholder="t('gems.chat.token')" :aria-label="t('gems.chat.token')" data-test="gem-chat-token" />
      <button type="submit" class="h-9 px-4 rounded-lg kt-text-body font-medium bg-iolite text-white hover:bg-iolite-shadow disabled:opacity-50" :disabled="!token.trim() || busy" data-control="chat.connect" data-test="gem-chat-send">{{ t(busy ? "gems.chat.connecting" : "gems.chat.connect") }}</button>
    </div>
  </form>
</template>

<script setup>
import { computed, ref } from "vue"

import { stepParts } from "@/features/gems/tell/chat/steps"
import { useI18n } from "@/platform/i18n/i18n"
import { useLocaleStore } from "@/platform/i18n/locale"

/** Connects a bot: the app, its steps and one field for the token, which is never shown again. */
const props = defineProps({
  apps: { type: Array, required: true },
  // `(app, token)` → whether it was taken.
  connect: { type: Function, required: true },
})
const emit = defineEmits(["done"])

const { t } = useI18n()
const locale = useLocaleStore()
const name = ref("")
const token = ref("")
const busy = ref(false)
const app = computed(() => props.apps.find((one) => one.name === name.value) || props.apps[0])
const steps = computed(() => app.value.steps_i18n?.[locale.locale] || app.value.steps)

async function send() {
  busy.value = true
  const taken = await props.connect(app.value.name, token.value.trim())
  busy.value = false
  if (taken) emit("done")
}
</script>
