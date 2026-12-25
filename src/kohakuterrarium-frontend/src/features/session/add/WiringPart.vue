<template>
  <section ref="part" class="kt-v2-line border-t pt-4 flex flex-col gap-3" data-test="add-wiring">
    <button type="button" class="kt-tap-around w-full flex items-start gap-2 text-left" :aria-expanded="open" data-test="add-wiring-toggle" @click="toggle">
      <span class="mt-0.5 shrink-0 text-warm-500" :class="open ? 'i-carbon-chevron-down' : 'i-carbon-chevron-right'" />
      <span class="min-w-0 flex-1 flex flex-col gap-0.5">
        <span class="kt-text-body text-warm-800 dark:text-warm-100 break-words" data-test="add-wiring-told">{{ told }}</span>
        <span v-if="!open && there" class="kt-text-caption text-warm-500 break-words" data-test="add-wiring-there">{{ there }}</span>
      </span>
      <span v-if="!open" class="shrink-0 kt-text-body text-iolite dark:text-iolite-light">{{ t("add.wiring.choose") }}</span>
    </button>

    <template v-if="open">
      <div class="flex flex-wrap items-center gap-2">
        <input v-model="newChannel" class="kt-v2-edge kt-v2-panel px-3 rounded-lg border h-8 w-52 kt-text-body text-warm-800 dark:text-warm-100 placeholder:text-warm-500 focus:outline-none focus:border-iolite" :placeholder="t('add.newChannel')" data-test="add-new-channel" @keydown.enter.prevent="addNewChannel" @change="addNewChannel" />
        <button type="button" class="kt-v2-edge kt-v2-panel h-8 px-3 rounded-lg border kt-text-body font-medium text-iolite dark:text-iolite-light hover:border-iolite/50 disabled:text-warm-400 disabled:cursor-not-allowed" :disabled="!newChannel.trim()" data-test="add-new-channel-btn" @click="addNewChannel">+ {{ t("add.createChannel") }}</button>
        <span v-if="newChannelError || errors.newChannels" class="kt-text-caption text-coral">{{ newChannelError ? t(newChannelError) : errors.newChannels }}</span>
      </div>
      <div class="grid grid-cols-[150px_minmax(0,1fr)] max-sm:grid-cols-1 gap-x-3 gap-y-3 max-sm:gap-y-1.5 items-start kt-text-body">
        <span class="pt-1.5 text-warm-500">{{ t("add.listens") }}</span>
        <ChipToggles v-model="listen" :label="t('add.listens')" v-bind="chips" @remove="removeNewChannel" />
        <span class="pt-1.5 text-warm-500">{{ t("add.sends") }}</span>
        <ChipToggles v-model="send" :label="t('add.sends')" v-bind="chips" @remove="removeNewChannel" />
        <span class="pt-1.5 text-warm-500">{{ t("add.outputTo") }}</span>
        <div class="flex flex-col gap-1">
          <el-select v-model="outputTo" :aria-label="t('add.outputTo')" size="default" class="!w-64 max-sm:!w-full" :placeholder="t('add.outputNone')" clearable data-test="add-output-to">
            <el-option v-for="c in creatures" :key="c" :label="c" :value="c" />
          </el-select>
          <span v-if="errors.outputTo" class="kt-text-caption text-coral">{{ errors.outputTo }}</span>
        </div>
        <span class="pt-1.5 text-warm-500">{{ t("add.inputsFrom") }}</span>
        <div class="flex flex-col gap-1">
          <ChipToggles v-model="inputsFrom" :label="t('add.inputsFrom')" :options="creatures" :empty="t('add.noCreatures')" />
          <span v-if="errors.inputsFrom" class="kt-text-caption text-coral">{{ errors.inputsFrom }}</span>
        </div>
      </div>
    </template>
  </section>
</template>

<script setup>
import { computed, nextTick, ref, watch } from "vue"

import ChipToggles from "@/features/session/add/ChipToggles.vue"
import { isValidName } from "@/features/session/model/add/addPlan"
import { useV2T } from "@/features/session/model/v2Strings"
import { smoothScroll } from "@/platform/device/motion"

/** Whom a new creature talks with: one line that says it, and behind it the channels and the wires. */
const props = defineProps({
  // Of what the new creature is made; another choice empties the box for a new channel.
  kind: { type: String, required: true },
  creatures: { type: Array, required: true },
  channels: { type: Array, required: true },
  // `{newChannels, outputTo, inputsFrom}`: what is wrong, in words.
  errors: { type: Object, default: () => ({}) },
})
const listen = defineModel("listen", { type: Array, required: true })
const send = defineModel("send", { type: Array, required: true })
const newChannels = defineModel("newChannels", { type: Array, required: true })
const outputTo = defineModel("outputTo", { type: String, default: "" })
const inputsFrom = defineModel("inputsFrom", { type: Array, required: true })

const t = useV2T()
const part = ref(null)
const unfolded = ref(false)
const newChannel = ref("")
const newChannelError = ref("")

const open = computed(() => unfolded.value || Object.keys(props.errors).length > 0)
const options = computed(() => [...props.channels, ...newChannels.value])
const chips = computed(() => ({ options: options.value, marked: newChannels.value, markLabel: t("add.newTag"), prefix: "#", empty: t("add.noChannels"), removeLabel: t("add.remove") }))

const named = (channels) => channels.map((c) => `#${c}`).join(", ")
const told = computed(() => {
  const both = listen.value.length > 0 && String(listen.value) === String(send.value)
  if (both && !outputTo.value && !inputsFrom.value.length) return t("add.wiring.talks", { channels: named(listen.value) })
  const parts = [listen.value.length && t("add.wiring.listens", { channels: named(listen.value) }), send.value.length && t("add.wiring.sends", { channels: named(send.value) }), outputTo.value && t("add.wiring.output", { creature: outputTo.value }), inputsFrom.value.length && t("add.wiring.inputs", { creatures: inputsFrom.value.join(", ") })].filter(Boolean)
  return parts.join(" · ") || t("add.wiring.nobody")
})
const there = computed(() => {
  const free = props.channels.filter((c) => !listen.value.includes(c) && !send.value.includes(c))
  return free.length ? t("add.wiring.there", { channels: named(free) }) : ""
})

watch(
  () => props.kind,
  () => (newChannel.value = newChannelError.value = ""),
)

async function toggle() {
  unfolded.value = !open.value
  await nextTick()
  if (unfolded.value) part.value?.scrollIntoView?.({ block: "nearest", behavior: smoothScroll() })
}

function addNewChannel() {
  const name = newChannel.value.trim()
  newChannelError.value = ""
  if (!name) return
  if (!isValidName(name)) newChannelError.value = "add.err.nameFormat"
  else if (options.value.includes(name)) newChannelError.value = "add.err.channelTaken"
  if (newChannelError.value) return
  for (const list of [newChannels, listen, send]) list.value = [...list.value, name]
  newChannel.value = ""
}

function removeNewChannel(name) {
  for (const list of [newChannels, listen, send]) list.value = list.value.filter((c) => c !== name)
}
</script>
