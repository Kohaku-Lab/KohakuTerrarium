<template>
  <PictureChoices :all="all" :model="told.whose === 'here' ? told.model : ''" :follow="t(told.whose === 'creature' ? 'pictureModel.asCreature' : 'pictureModel.asSettings')" :follow-detail="followed" :last="told.last_whose === 'here' ? told.last_pictures : null" :follow-last="followLast" :references="told.references" :busy="pictures.busy.value" :error="pictures.error.value" @choose="pictures.choose" />
</template>

<script setup>
import { computed } from "vue"

import PictureChoices from "@/features/models/pictures/PictureChoices.vue"
import { lastWords, pictureWords } from "@/features/models/pictures/usePictures"
import { usePictureSettings } from "@/features/models/pictures/usePictureSettings"
import { useI18n } from "@/platform/i18n/i18n"

/** The picture model of one creature in its conversation; `pictures` is of `usePictures`. */
const props = defineProps({ pictures: { type: Object, required: true } })

const { t } = useI18n()
const all = usePictureSettings()
const told = computed(() => props.pictures.told.value)
const followed = computed(() => {
  if (told.value.whose === "here") return ""
  return told.value.whose === "nobody" ? pictureWords(told.value, t) : told.value.name
})
const followLast = computed(() => {
  if (told.value.last_whose === "here") return t("pictureModel.asSettings")
  return t("pictureModel.asSettingsNow", { now: lastWords(told.value.last_pictures, t) })
})
</script>
