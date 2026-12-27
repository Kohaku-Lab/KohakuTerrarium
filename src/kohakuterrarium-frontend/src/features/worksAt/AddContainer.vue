<template>
  <div class="flex flex-col gap-3">
    <p v-if="problem" class="m-0 kt-text-body text-coral-shadow dark:text-coral-light" data-test="place-no-docker">{{ signsShown(problem) }}</p>
    <section class="kt-v2-edge kt-v2-panel rounded-xl border px-3 py-3 flex flex-col gap-2.5">
      <div>
        <h4 class="m-0 kt-text-body font-medium text-warm-800 dark:text-warm-100">{{ t("worksAt.newContainer") }}</h4>
        <p class="m-0 mt-0.5 kt-text-caption text-warm-500">{{ t("worksAt.newContainer.hint") }}</p>
      </div>
      <PlaceField v-if="choosesImage" v-model="image" mono :label="t('worksAt.image')" :placeholder="places.image" test-id="place-image" />
      <button v-else type="button" class="self-start p-0 bg-transparent border-none kt-text-caption text-warm-500 hover:text-warm-700 dark:hover:text-warm-300" data-test="place-choose-image" @click="choosesImage = true">
        {{ places.image }} · <span class="underline underline-offset-2">{{ t("worksAt.otherImage") }}</span>
      </button>
      <p v-if="making" class="m-0 kt-text-caption text-warm-600 dark:text-warm-300" role="status"><span class="i-carbon-circle-dash animate-spin align-[-2px] mr-1.5" />{{ signsShown(said) || t("worksAt.fetching") }}</p>
      <div>
        <button type="button" class="h-8 [@media(pointer:coarse)]:h-11 px-4 rounded-lg kt-text-body bg-iolite text-white hover:bg-iolite-shadow disabled:opacity-50" :disabled="making || !!problem" data-test="place-new-container" @click="make">{{ t("worksAt.newContainer") }}</button>
      </div>
    </section>
    <section v-if="found.length" class="flex flex-col gap-1">
      <h4 class="m-0 kt-text-body font-medium text-warm-600 dark:text-warm-300">{{ t("worksAt.thereAlready") }}</h4>
      <div v-if="shown.length" class="kt-v2-edge rounded-xl border overflow-hidden max-h-56 overflow-y-auto">
        <PlaceRow v-for="one in shown" :key="one.name" :name="one.name" :detail="[one.image, one.running ? '' : t('worksAt.isOff')].filter(Boolean).join(' · ')" icon="i-carbon-cube" :test-id="`container-${one.name}`" :disabled="making" @pick="use(one)" />
      </div>
      <button v-if="stopped.length && !unfolded" type="button" class="self-start p-0 bg-transparent border-none kt-text-caption text-warm-500 hover:text-warm-700 dark:hover:text-warm-300" data-test="containers-stopped" @click="unfolded = true"><span class="i-carbon-chevron-right align-[-2px] mr-1" />{{ t("worksAt.stopped", { n: stopped.length }) }}</button>
    </section>
    <PlaceCheck :told="told" :error="error || failure" :busy="busy" @make-folder="makeFolder" />
  </div>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import { signsShown } from "@/design/format/signs"
import PlaceCheck from "@/features/worksAt/PlaceCheck.vue"
import PlaceField from "@/features/worksAt/PlaceField.vue"
import PlaceRow from "@/features/worksAt/PlaceRow.vue"
import { reasonText, refusalText } from "@/features/worksAt/reasons"
import { usePlaceCheck } from "@/features/worksAt/usePlaceCheck"
import { useI18n } from "@/platform/i18n/i18n"
import { usePlacesStore } from "@/state/places/places"
import { placesAPI } from "@/state/places/placesApi"

/** A container of KT's own with one press, or one that is there already. */
const props = defineProps({ node: { type: String, default: "_host" } })
const emit = defineEmits(["added"])

const { t } = useI18n()
const places = usePlacesStore()
const { told, error, busy, check, makeFolder } = usePlaceCheck({ node: () => props.node, t })
const image = ref("")
const choosesImage = ref(false)
const found = ref([])
/** Those that KT made come first, then what runs; the others wait behind a press. */
const stopped = computed(() => found.value.filter((one) => !one.ours && !one.running))
const unfolded = ref(false)
const shown = computed(() => [...found.value.filter((one) => one.ours), ...found.value.filter((one) => !one.ours && one.running), ...(unfolded.value ? stopped.value : [])])
const problem = ref("")
const failure = ref("")
const making = ref(false)
const said = ref("")
let left = false

onMounted(async () => {
  try {
    const answer = await placesAPI.containers(props.node)
    found.value = answer.containers.filter((one) => !places.places.some((saved) => saved.text.startsWith(`container:${one.name}`)))
    problem.value = answer.code ? reasonText({ code: answer.code, message: answer.problem }, t) : ""
  } catch (err) {
    failure.value = refusalText(err, t)
  }
})
onBeforeUnmount(() => (left = true))

/** `name`, with a number while another place is called so. */
function freeName(name) {
  const taken = new Set(places.places.map((one) => one.name))
  let free = name
  for (let n = 2; taken.has(free); n += 1) free = `${name} ${n}`
  return free
}

async function make() {
  making.value = true
  failure.value = said.value = ""
  try {
    let job = await placesAPI.newContainer(image.value.trim(), props.node)
    while (job.state === "running" && !left) {
      job = await placesAPI.job(job.job_id, job.version)
      said.value = job.progress?.text || ""
    }
    if (left) return
    if (job.state !== "done") throw new Error(job.error?.message || t("worksAt.failed"))
    await save(job.result.text, freeName(t("worksAt.newContainer.name")), true)
  } catch (err) {
    failure.value = refusalText(err, t)
  } finally {
    making.value = false
  }
}

async function use(one) {
  const text = `container:${one.name}`
  if (await check(text)) await save(text, freeName(one.name), false).catch((err) => (failure.value = refusalText(err, t)))
}

async function save(text, name, madeHere) {
  const saved = await places.save({ text, name, made_here: madeHere })
  emit("added", { place: saved.name, folder: saved.folder })
}
</script>
