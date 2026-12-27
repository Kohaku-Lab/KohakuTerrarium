<template>
  <div class="w-full flex flex-col gap-3" data-test="kept-program">
    <template v-if="kept.stage">
      <p :class="HINT" role="status" class="flex items-center gap-2" data-test="kept-stage"><span class="i-carbon-circle-dash animate-spin shrink-0" aria-hidden="true" />{{ doing }}</p>
      <div v-if="part" class="h-1.5 rounded-full overflow-hidden bg-warm-200 dark:bg-warm-800" role="progressbar" :aria-valuenow="part" aria-valuemin="0" aria-valuemax="100"><div class="h-full rounded-full bg-iolite" :style="{ width: `${part}%` }" /></div>
      <button type="button" :class="SECONDARY" class="self-start" data-test="kept-stop" @click="run(keptAPI.stop)">{{ t("kept.stop") }}</button>
    </template>

    <template v-else-if="!kept.version">
      <p :class="HINT">{{ t("kept.about", { program: source.provider_name, download: size(kept.expects.download), size: size(kept.expects.size) }) }}</p>
      <button type="button" :class="PRIMARY" class="self-start" data-control="setup.keep" data-test="kept-install" @click="install">{{ t(kept.begun ? "kept.goOn" : "kept.install") }}</button>
    </template>

    <template v-else>
      <template v-if="!source.usable">
        <p :class="HINT">{{ t("kept.signIn.about", { program: source.provider_name }) }}</p>
        <button type="button" :class="PRIMARY" class="self-start" data-control="setup.keep.sign-in" data-test="kept-sign-in" @click="signing = true">{{ t("kept.signIn") }}</button>
        <ProgramSignIn v-if="signing" :program="source.provider" :name="source.provider_name" @close="leave" @done="signedIn" />
      </template>
      <div class="flex flex-wrap items-center gap-x-4">
        <p :class="HINT" data-test="kept-version">{{ t("kept.version", { version: kept.version, size: size(kept.size) }) }}</p>
        <button v-if="kept.newer" type="button" :class="LINK" data-test="kept-update" @click="install">{{ t("kept.update", { version: kept.newer }) }}</button>
        <button type="button" :class="LINK" data-test="kept-remove" @click="run(keptAPI.remove)">{{ t("kept.remove") }}</button>
      </div>
    </template>
    <p v-if="fault" :class="ERROR" role="alert" class="break-words" data-test="kept-fault">{{ fault }}</p>
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, ref } from "vue"

import { ERROR, HINT, LINK, PRIMARY, SECONDARY } from "@/features/accounts/hosts/fields/styles"
import { errorOf } from "@/features/setup/sessions"
import { keptAPI } from "@/state/connect/keptApi"
import { useInstalls } from "@/state/setup/installs"
import { useI18n } from "@/platform/i18n/i18n"
import { lazyView } from "@/platform/pageVersion/lazyView"

const ProgramSignIn = lazyView(() => import("@/features/setup/screen/sources/ProgramSignIn.vue"), { prefetch: false })

/**
 * A program that KT itself installs on the phone it runs on, `source.kept`: the download from
 * its maker, the sign-in, a newer version, and its removal. `search` tells that the ways have to
 * be looked for again.
 */
const props = defineProps({ source: { type: Object, required: true } })
const emit = defineEmits(["search"])

const LOOK_MS = 700
const { t } = useI18n()
const installs = useInstalls()
const kept = ref(props.source.kept)
const signing = ref(false)
const failed = ref("")
let gone = false
// Counts what was pressed: an answer asked for before that is out of date.
let pressed = 0
let timer = 0

const size = (bytes) => `${Math.round(bytes / 1e6)} MB`
const part = computed(() => (kept.value.stage === "fetching" && kept.value.total ? Math.round((100 * kept.value.done) / kept.value.total) : 0))
const doing = computed(() => {
  const { stage, done, total } = kept.value
  if (stage !== "fetching" || !done) return t(`kept.stage.${stage}`)
  return total ? t("kept.arrived", { done: size(done), total: size(total) }) : t("kept.arrivedSome", { done: size(done) })
})
const fault = computed(() => failed.value || kept.value.fault || "")

/** Take what is so now; look again while something is being done. */
function take(found) {
  if (gone) return
  const before = kept.value.version
  kept.value = found.kept
  // The page was loaded anew while the program waits for the login.
  if (found.signing_in) signing.value = true
  clearTimeout(timer)
  if (before !== found.kept.version) emit("search")
  if (found.kept.stage) timer = setTimeout(look, LOOK_MS)
}

async function look() {
  const before = pressed
  try {
    const found = await keptAPI.look(props.source.provider)
    if (before === pressed) take(found)
  } catch {
    // The phone may have put the page to sleep for a moment.
    if (!gone && before === pressed) timer = setTimeout(look, 3 * LOOK_MS)
  }
}

async function run(what, ...given) {
  failed.value = ""
  const mine = ++pressed
  clearTimeout(timer)
  try {
    const found = await what(props.source.provider, ...given)
    if (mine === pressed) take(found)
  } catch (error) {
    failed.value = errorOf(error)
    if (mine === pressed) look()
  }
}

/** From now on it stands among what KT installs. */
async function install() {
  await run(keptAPI.install)
  await installs.look()
}

function leave() {
  signing.value = false
  run(keptAPI.endSignIn)
}

function signedIn() {
  signing.value = false
  emit("search")
}

look()
onBeforeUnmount(() => {
  gone = true
  clearTimeout(timer)
})
</script>
