<template>
  <section ref="part" class="kt-v2-line border-t pt-4 flex flex-col gap-3" data-test="add-wiring">
    <button type="button" class="kt-tap-around w-full flex items-start gap-2 text-left" :aria-expanded="open" data-test="add-wiring-toggle" @click="toggle">
      <span class="mt-0.5 shrink-0 text-warm-500" :class="open ? 'i-carbon-chevron-down' : 'i-carbon-chevron-right'" />
      <span class="min-w-0 flex-1 flex flex-col gap-0.5">
        <span class="text-[13px] text-warm-800 dark:text-warm-100 break-words" data-test="add-wiring-told">{{ told }}</span>
        <span v-if="!open && there" class="text-[11px] text-warm-500 break-words" data-test="add-wiring-there">{{ there }}</span>
      </span>
      <span v-if="!open" class="shrink-0 text-xs text-iolite dark:text-iolite-light">{{ t("add.wiring.choose") }}</span>
    </button>

    <template v-if="open">
      <div class="flex flex-wrap items-center gap-2">
        <input v-model="newChannel" class="kt-v2-edge kt-v2-panel px-3 rounded-lg border h-8 w-52 text-xs text-warm-800 dark:text-warm-100 placeholder:text-warm-500 focus:outline-none focus:border-iolite" :placeholder="t('add.newChannel')" data-test="add-new-channel" @keydown.enter.prevent="addNewChannel" />
        <button type="button" class="kt-v2-edge kt-v2-panel h-8 px-3 rounded-lg border text-xs font-medium text-iolite dark:text-iolite-light hover:border-iolite/50 disabled:text-warm-400 disabled:cursor-not-allowed" :disabled="!newChannel.trim()" data-test="add-new-channel-btn" @click="addNewChannel">+ {{ t("add.createChannel") }}</button>
        <span v-if="newChannelError || errors.newChannels" class="text-[11px] text-coral">{{ newChannelError ? t(newChannelError) : errors.newChannels }}</span>
      </div>
      <div class="grid grid-cols-[150px_minmax(0,1fr)] max-sm:grid-cols-1 gap-x-3 gap-y-3 max-sm:gap-y-1.5 items-start text-xs">
        <template v-for="way in ['listen', 'send']" :key="way">
          <span class="pt-1.5 text-warm-500">{{ t(way === "listen" ? "add.listens" : "add.sends") }}</span>
          <ChipToggles v-model="form[way]" :options="options" :marked="form.newChannels" :mark-label="t('add.newTag')" prefix="#" :empty="t('add.noChannels')" :remove-label="t('add.remove')" @remove="removeNewChannel" />
        </template>
        <span class="pt-1.5 text-warm-500">{{ t("add.outputTo") }}</span>
        <div class="flex flex-col gap-1">
          <el-select v-model="form.outputTo" size="default" class="!w-64 max-sm:!w-full" :placeholder="t('add.outputNone')" clearable data-test="add-output-to">
            <el-option v-for="c in creatures" :key="c" :label="c" :value="c" />
          </el-select>
          <span v-if="errors.outputTo" class="text-[11px] text-coral">{{ errors.outputTo }}</span>
        </div>
        <span class="pt-1.5 text-warm-500">{{ t("add.inputsFrom") }}</span>
        <div class="flex flex-col gap-1">
          <ChipToggles v-model="form.inputsFrom" :options="creatures" :empty="t('add.noCreatures')" />
          <span v-if="errors.inputsFrom" class="text-[11px] text-coral">{{ errors.inputsFrom }}</span>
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

/** Whom a new creature talks with: one line that says it, and behind it the channels and the wires. */
const props = defineProps({
  // The reactive form of the dialog; its wiring is changed in place.
  form: { type: Object, required: true },
  creatures: { type: Array, required: true },
  channels: { type: Array, required: true },
  // `{newChannels, outputTo, inputsFrom}`: what is wrong, in words.
  errors: { type: Object, default: () => ({}) },
})

const t = useV2T()
const part = ref(null)
const unfolded = ref(false)
const newChannel = ref("")
const newChannelError = ref("")

const open = computed(() => unfolded.value || Object.keys(props.errors).length > 0)
const options = computed(() => [...props.channels, ...props.form.newChannels])

const named = (channels) => channels.map((c) => `#${c}`).join(", ")
const told = computed(() => {
  const { listen, send, outputTo, inputsFrom } = props.form
  const parts = [listen.length && t("add.wiring.listens", { channels: named(listen) }), send.length && t("add.wiring.sends", { channels: named(send) }), outputTo && t("add.wiring.output", { creature: outputTo }), inputsFrom.length && t("add.wiring.inputs", { creatures: inputsFrom.join(", ") })].filter(Boolean)
  return parts.join(" · ") || t("add.wiring.nobody")
})
const there = computed(() => {
  const free = props.channels.filter((c) => !props.form.listen.includes(c) && !props.form.send.includes(c))
  return free.length ? t("add.wiring.there", { channels: named(free) }) : ""
})

watch(
  () => props.form.kind,
  () => (newChannel.value = newChannelError.value = ""),
)

async function toggle() {
  unfolded.value = !open.value
  await nextTick()
  if (unfolded.value) part.value?.scrollIntoView?.({ block: "nearest", behavior: "smooth" })
}

function addNewChannel() {
  const { form } = props
  const name = newChannel.value.trim()
  newChannelError.value = ""
  if (!name) return
  if (!isValidName(name)) newChannelError.value = "add.err.nameFormat"
  else if (options.value.includes(name)) newChannelError.value = "add.err.channelTaken"
  if (newChannelError.value) return
  form.newChannels = [...form.newChannels, name]
  form.listen = [...form.listen, name]
  form.send = [...form.send, name]
  newChannel.value = ""
}

function removeNewChannel(name) {
  for (const list of ["newChannels", "listen", "send"]) props.form[list] = props.form[list].filter((c) => c !== name)
}
</script>
