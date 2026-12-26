<template>
  <div class="flex flex-col gap-3">
    <p class="m-0 kt-text-body text-warm-600 dark:text-warm-300">{{ t("worksAt.calls.about") }}</p>
    <template v-if="line">
      <div class="flex flex-col gap-1.5">
        <span class="kt-text-body font-medium text-warm-700 dark:text-warm-200">{{ t("worksAt.calls.paste") }}</span>
        <CommandLine :command="stays ? line.line_stay : line.line" data-test="place-call-line" />
        <span class="kt-text-caption text-warm-500">{{ t("worksAt.calls.once") }}</span>
      </div>
      <label class="flex items-start gap-2.5 kt-text-body text-warm-700 dark:text-warm-200"><input v-model="stays" type="checkbox" class="mt-1" data-test="place-call-stays" />{{ t("worksAt.calls.stays") }}</label>
      <p v-if="caller" class="m-0 kt-text-body text-aquamarine-shadow dark:text-aquamarine-light" role="status" data-test="place-called">{{ t("worksAt.calls.here", { name: caller }) }}</p>
      <p v-else-if="isOver" class="m-0 kt-text-body text-warm-600 dark:text-warm-300" role="status">{{ t("worksAt.calls.over") }}</p>
      <p v-else class="m-0 kt-text-body text-warm-500" role="status"><span class="i-carbon-circle-dash animate-spin align-[-2px] mr-1.5" />{{ t("worksAt.calls.waiting") }}</p>
      <div class="flex justify-end gap-2">
        <button v-if="isOver" type="button" :class="MAIN" data-test="place-call-again" @click="ask">{{ t("worksAt.calls.again") }}</button>
        <button v-else type="button" :class="MAIN" :disabled="!caller" data-test="place-call-use" @click="$emit('added', { place: CALLED + caller, folder: '' })">{{ t("worksAt.addIt") }}</button>
      </div>
    </template>
    <template v-else-if="asked">
      <p class="m-0 kt-text-body text-amber-shadow dark:text-amber-light" data-test="place-no-address">{{ t("worksAt.calls.noAddress") }}</p>
      <div>
        <button type="button" :class="MAIN" data-test="place-open-address" @click="openAddress">{{ t("worksAt.calls.open") }}</button>
      </div>
    </template>
    <p v-if="error" class="m-0 kt-text-caption text-coral" role="alert">{{ error }}</p>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import CommandLine from "@/features/accounts/hosts/fields/CommandLine.vue"
import { refusalText } from "@/features/worksAt/reasons"
import { useI18n } from "@/platform/i18n/i18n"
import { CALLED, usePlacesStore } from "@/state/places/places"
import { placesAPI } from "@/state/places/placesApi"
import { openSettingsSection } from "@/state/settings/settingsNav"

/** The line that a machine without SSH calls KT with, and the wait until it does. */
const emit = defineEmits(["added", "left"])

const MAIN = "h-8 [@media(pointer:coarse)]:h-11 px-4 rounded-lg kt-text-body bg-iolite text-white hover:bg-iolite-shadow disabled:opacity-50"
const LOOK_MS = 1500

const { t } = useI18n()
const places = usePlacesStore()
const lines = ref([])
const asked = ref(false)
const stays = ref(false)
const state = ref("waiting")
const caller = ref("")
const error = ref("")
/** The address opened for other devices reaches farther than the home network. */
const line = computed(() => lines.value.find((one) => one.kind === "opened") || lines.value[0] || null)
const isOver = computed(() => state.value === "over" && !caller.value)
let timer = 0

async function ask() {
  clearTimeout(timer)
  state.value = "waiting"
  error.value = ""
  try {
    lines.value = (await placesAPI.newCall()).lines
    if (line.value) timer = setTimeout(look, LOOK_MS)
  } catch (err) {
    error.value = refusalText(err, t)
  } finally {
    asked.value = true
  }
}

async function look() {
  try {
    const told = await placesAPI.call(line.value.code)
    state.value = told.state
    if (told.state === "used" && told.name) {
      caller.value = told.name
      await places.refresh()
      return
    }
  } catch {
    /* asked again below */
  }
  if (state.value !== "over") timer = setTimeout(look, LOOK_MS)
}

function openAddress() {
  openSettingsSection("remote")
  emit("left")
}

onMounted(ask)
onBeforeUnmount(() => clearTimeout(timer))
</script>
