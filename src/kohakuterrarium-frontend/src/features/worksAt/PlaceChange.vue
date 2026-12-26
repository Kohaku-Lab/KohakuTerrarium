<template>
  <ModalShell :title="t('worksAt.change')" @close="$emit('close')">
    <form id="place-change" class="flex flex-col gap-3" data-test="place-change" @submit.prevent="save">
      <PlaceField v-model="name" :label="t('worksAt.name')" test-id="place-change-name" />
      <PlaceField v-model="folder" mono :label="t('worksAt.folder')" :placeholder="t('worksAt.folderHome')" test-id="place-change-folder" />
      <label v-if="places.mayOpen && auth.multiUserEnabled" class="flex items-start gap-2.5 kt-text-body text-warm-700 dark:text-warm-200">
        <input v-model="forAccounts" type="checkbox" class="mt-1" data-test="place-for-accounts" />
        <span
          >{{ t("worksAt.forAccounts") }}<span class="block kt-text-caption text-warm-500">{{ t("worksAt.forAccounts.hint") }}</span></span
        >
      </label>
      <p v-if="error" class="m-0 kt-text-caption text-coral" role="alert">{{ error }}</p>
    </form>
    <template #footer>
      <div class="flex justify-end gap-2">
        <button type="button" class="h-8 px-4 rounded-lg kt-text-body text-warm-600 dark:text-warm-300 hover:bg-warm-200/60 dark:hover:bg-warm-800" @click="$emit('close')">{{ t("common.cancel") }}</button>
        <button type="submit" form="place-change" class="h-8 px-4 rounded-lg kt-text-body bg-iolite text-white hover:bg-iolite-shadow disabled:opacity-50" :disabled="!name.trim() || busy" data-test="place-change-save">{{ t("common.save") }}</button>
      </div>
    </template>
  </ModalShell>
</template>

<script setup>
import { ref } from "vue"

import ModalShell from "@/design/ModalShell.vue"
import PlaceField from "@/features/worksAt/PlaceField.vue"
import { refusalText } from "@/features/worksAt/reasons"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"
import { placeText, usePlacesStore } from "@/state/places/places"

/** The name and the folder of a saved place, and whether accounts with limits may use it. */
const props = defineProps({ place: { type: Object, required: true } })
const emit = defineEmits(["close", "renamed"])

const { t } = useI18n()
const places = usePlacesStore()
const auth = useAuthStore()
const name = ref(props.place.name)
const folder = ref(props.place.folder)
const forAccounts = ref(!!props.place.saved.for_accounts)
const busy = ref(false)
const error = ref("")

async function save() {
  busy.value = true
  error.value = ""
  try {
    const text = placeText(props.place.base, folder.value.trim())
    const kept = { made_here: !!props.place.saved.made_here, for_accounts: forAccounts.value }
    const saved = await places.save({ text, name: name.value.trim(), ...kept }, props.place.name)
    emit("renamed", { was: props.place.id, id: saved.name })
    emit("close")
  } catch (err) {
    error.value = refusalText(err, t)
  } finally {
    busy.value = false
  }
}
</script>
