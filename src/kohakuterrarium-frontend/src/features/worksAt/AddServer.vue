<template>
  <form class="flex flex-col gap-3" @submit.prevent="add">
    <PlaceField v-model="login" mono :label="t('worksAt.login')" placeholder="user@host" :hint="t('worksAt.login.hint')" test-id="place-login" />
    <PlaceField v-model="folder" mono :label="t('worksAt.folder')" :placeholder="t('worksAt.folderHome')" test-id="place-folder" />
    <PlaceField v-model="name" :label="t('worksAt.name')" :placeholder="suggested || t('worksAt.name.example')" test-id="place-name" />
    <PlaceCheck :told="told" :error="error" :busy="busy" @know="know" @make-folder="makeFolder" />
    <div class="flex flex-wrap items-center justify-end gap-2">
      <button type="button" class="kt-v2-edge kt-v2-panel h-8 [@media(pointer:coarse)]:h-11 px-3 rounded-lg border kt-text-body text-warm-700 dark:text-warm-200 hover:border-iolite/50 disabled:opacity-50" :disabled="!login.trim() || busy" data-test="place-test" @click="check(text)">{{ t(busy ? "worksAt.testing" : "worksAt.test") }}</button>
      <button type="submit" :class="isAsked ? 'kt-v2-edge kt-v2-panel border text-warm-700 dark:text-warm-200 hover:border-iolite/50' : 'bg-iolite text-white hover:bg-iolite-shadow'" class="h-8 [@media(pointer:coarse)]:h-11 px-4 rounded-lg kt-text-body disabled:opacity-50" :disabled="!login.trim() || busy" data-test="place-save">{{ t(isKnownBad ? "worksAt.addAnyway" : "worksAt.addIt") }}</button>
    </div>
  </form>
</template>

<script setup>
import { computed, ref, watch } from "vue"

import PlaceCheck from "@/features/worksAt/PlaceCheck.vue"
import PlaceField from "@/features/worksAt/PlaceField.vue"
import { refusalText } from "@/features/worksAt/reasons"
import { usePlaceCheck } from "@/features/worksAt/usePlaceCheck"
import { useI18n } from "@/platform/i18n/i18n"
import { placeText, usePlacesStore } from "@/state/places/places"

/**
 * A server that is reached with the user's own SSH. Adding it tries it first; one that
 * does not answer now can be added with a second press.
 */
const props = defineProps({ node: { type: String, default: "_host" } })
const emit = defineEmits(["added"])

const { t } = useI18n()
const places = usePlacesStore()
const login = ref("")
const folder = ref("")
const name = ref("")
const { told, error, busy, check, know, makeFolder, forget } = usePlaceCheck({ node: () => props.node, t })

const text = computed(() => placeText(login.value.trim(), folder.value.trim()))
/** `dev@vps.example:2222` is called `vps`. */
const suggested = computed(
  () =>
    login.value
      .trim()
      .replace(/^ssh:\/\//, "")
      .replace(/^[^@]*@/, "")
      .replace(/:\d+$/, "")
      .split(".")[0],
)
const isKnownBad = computed(() => !!told.value && (!told.value.ok || told.value.about.folder?.exists === false))
/** Whether the question about a new server stands, whose answer goes before all else. */
const isAsked = computed(() => !!told.value?.reason?.key)
watch(text, forget)

async function add() {
  if (!login.value.trim() || busy.value) return
  if (!told.value && !(await check(text.value))) return
  try {
    const saved = await places.save({ text: text.value, name: name.value.trim() || suggested.value })
    emit("added", { place: saved.name, folder: saved.folder })
  } catch (err) {
    told.value = null
    error.value = refusalText(err, t)
  }
}
</script>
