<template>
  <NewSession v-if="starting" :given="given" @close="starting = false" @started="$emit('close')" />
  <AppSheet v-else :title="t(isEmpty ? 'atHand.write' : 'atHand.give')" test-id="to-whom" @close="$emit('close')">
    <p v-if="!isEmpty" class="m-0 px-4 pt-3 kt-text-body text-warm-600 dark:text-warm-300 line-clamp-2 break-words" data-test="to-whom-what">{{ what }}</p>
    <button v-for="one in people" :key="one.place" type="button" :class="ROW" :disabled="!!busy" data-test="to-whom-one" @click="take(one)">
      <LookFace :id="one.look" :size="36" chosen
        ><span class="w-9 h-9 shrink-0 rounded-full flex items-center justify-center bg-amber/20 text-amber-shadow dark:text-amber-light kt-text-title" aria-hidden="true">{{ Array.from(one.who)[0] }}</span></LookFace
      >
      <span class="flex-1 min-w-0">
        <span class="block truncate kt-text-emphasis text-warm-800 dark:text-warm-100">{{ one.who }}</span>
        <span v-if="one.session !== one.who" class="block truncate kt-text-caption text-warm-500">{{ one.session }}</span>
      </span>
      <span v-if="busy === one.place" class="i-carbon-circle-dash animate-spin text-warm-500" aria-hidden="true" />
    </button>
    <button type="button" :class="ROW" :disabled="!!busy" data-test="to-whom-new" @click="starting = true"><span class="w-9 h-9 shrink-0 flex items-center justify-center i-carbon-add kt-text-h2 text-iolite dark:text-iolite-light" aria-hidden="true" />{{ t("lab.new.title") }}</button>
  </AppSheet>
</template>

<script setup>
import { computed, ref, watchEffect } from "vue"

import AppSheet from "@/design/sheet/AppSheet.vue"
import LookFace from "@/features/looks/figure/LookFace.vue"
import NewSession from "@/features/newSession/NewSession.vue"
import { peopleNow } from "@/features/atHand/people"
import { leaveIn } from "@/features/atHand/wanted"
import { openPlace } from "@/features/places/places"
import { openTalk } from "@/features/places/talk"
import { useI18n } from "@/platform/i18n/i18n"
import { useConversationsStore } from "@/state/sessions/conversations"

/** Which conversation gets what was shared, or is written to. */
const props = defineProps({
  /** `{text, attachments}`; both empty when the user only wants to write. */
  given: { type: Object, required: true },
})
const emit = defineEmits(["close"])

const ROW = "kt-v2-line w-full min-h-14 flex items-center gap-3 px-4 py-2 border-x-0 border-t-0 border-b last:border-b-0 bg-transparent text-left kt-text-emphasis text-warm-800 dark:text-warm-100 active:bg-warm-200/60 dark:active:bg-warm-800"

const { t } = useI18n()
const starting = ref(false)
const busy = ref("")
const people = computed(() => peopleNow().filter((one) => one.place))
// With nobody to choose from it is a new conversation.
watchEffect(() => {
  if (useConversationsStore().asked && !people.value.length) starting.value = true
})
const isEmpty = computed(() => !props.given.text && !props.given.attachments.length)
const what = computed(() => [props.given.text, ...props.given.attachments.map((one) => one.name)].filter(Boolean).join(" · "))

async function take({ place }) {
  busy.value = place
  try {
    const id = await openTalk(place.slice("talk/".length), (id) => openPlace(["session", id]))
    if (!id) return
    leaveIn(id, props.given)
    emit("close")
  } finally {
    busy.value = ""
  }
}
</script>
