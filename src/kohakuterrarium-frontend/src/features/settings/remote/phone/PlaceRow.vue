<template>
  <SettingsRow v-if="shows" :title="t('phone.place')" :hint="t('phone.place.hint')" :status="note" :tone="tone" data-test="phone-place">
    <template v-if="told.places.length" #detail>
      <ul class="list-none m-0 mt-2 p-0 flex flex-col">
        <li v-for="one in told.places" :key="one.name" class="flex items-center gap-2 min-h-11 kt-text-body text-warm-800 dark:text-warm-100" data-test="phone-place-one">
          <span class="i-carbon-location shrink-0 text-warm-500" aria-hidden="true" />
          <span class="min-w-0 truncate">{{ one.name }}</span>
          <span class="shrink-0 kt-text-caption text-warm-500">{{ t("phone.place.within", { n: one.meters }) }}</span>
          <button type="button" class="ml-auto w-11 h-11 shrink-0 flex items-center justify-center rounded text-warm-500 hover:text-warm-800 dark:hover:text-warm-100" :aria-label="t('phone.place.remove', { name: one.name })" data-test="phone-place-remove" @click="drop(one.name)"><span class="i-carbon-trash-can" /></button>
        </li>
      </ul>
    </template>
    <KInput v-model="name" class="!w-44" maxlength="100" :placeholder="t('phone.place.example')" :aria-label="t('phone.place.name')" data-test="phone-place-name" />
    <KSelect v-model="meters" :options="CIRCLES" :aria-label="t('phone.place.circle')" data-test="phone-place-circle" />
    <KButton size="sm" :loading="looks" :disabled="!name.trim() || looks" data-test="phone-place-add" @click="add">{{ t("phone.place.add") }}</KButton>
    <KButton v-if="LACKS.includes(trouble)" size="sm" data-test="phone-place-allow" @click="hand('permitSettings')">{{ t("phone.permits.change") }}</KButton>
  </SettingsRow>
</template>

<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from "vue"

import KButton from "@/design/ActionButton.vue"
import KInput from "@/design/form/KInput.vue"
import KSelect from "@/design/form/KSelect.vue"
import SettingsRow from "@/design/settings/SettingsRow.vue"
import { hand, onHand } from "@/platform/device/phoneHands"
import { useI18n } from "@/platform/i18n/i18n"

/** The places at which the phone says that it arrives or leaves; who is woken is chosen where the times are set. */
const { t } = useI18n()
const CIRCLES = [100, 200, 500, 1000].map((value) => ({ value, label: `${value} m` }))
/** What Android has to allow first. */
const LACKS = ["no", "rough", "always"]
const TROUBLE = [...LACKS, "off", "lost", "failed"]

const shows = Boolean(hand("can").places)
const read = () => ({ places: [], ...(shows ? hand("places") : {}) })
const told = ref(read())
const name = ref("")
const meters = ref(200)
const looks = ref(false)
/** What became of the last one, as `Whereabouts.java` calls it. */
const became = ref("")

const trouble = computed(() => (TROUBLE.includes(became.value) ? became.value : told.value.places.length ? told.value.trouble : ""))
const note = computed(() => {
  if (looks.value) return t("phone.place.looks")
  if (trouble.value) return t(`phone.place.${trouble.value}`)
  return became.value === "kept" ? t("phone.place.kept") : ""
})
const tone = computed(() => (looks.value ? "muted" : trouble.value ? "warn" : "ok"))

function add() {
  became.value = ""
  looks.value = true
  hand("placeAdd", { name: name.value.trim(), meters: Number(meters.value) })
}

function drop(which) {
  became.value = ""
  hand("placeDrop", { name: which })
  told.value = read()
}

// The user comes back from the settings of Android.
function look() {
  if (document.visibilityState !== "visible" || looks.value) return
  told.value = read()
  if (LACKS.includes(became.value)) became.value = ""
}
const forget = onHand("place", (said) => {
  looks.value = false
  became.value = said.became
  told.value = read()
  if (said.became === "kept") name.value = ""
})
onMounted(() => document.addEventListener("visibilitychange", look))
onBeforeUnmount(() => {
  document.removeEventListener("visibilitychange", look)
  forget()
})
</script>
