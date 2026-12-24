<template>
  <p v-if="provider.newer" class="kt-text-caption text-warm-500 [overflow-wrap:anywhere]" data-test="older-package">
    {{ text }}
    <button v-if="mayUpdate" type="button" class="kt-tap-around text-iolite dark:text-iolite-light hover:underline" data-test="older-package-library" @click="openLibrary">{{ t("switcher.older.library") }}</button>
  </p>
</template>

<script setup>
import { getActivePinia } from "pinia"
import { computed } from "vue"

import { useTabsStore } from "@/features/shell/tabs/store/tabs"
import { useAuthStore } from "@/platform/hosts/auth"
import { useSharedT } from "@/platform/i18n/sharedT"

/**
 * One line at a provider whose package is behind, and the way to its update. `provider` has the
 * `package`, whether it is `listed` (can be asked for its models), and `newer`: the version
 * `installed`, the newer `version` ("" when there is only a newer state), and whether it is
 * `linked` to a folder of the user.
 */
const props = defineProps({ provider: { type: Object, required: true } })
const emit = defineEmits(["leave"])

const t = useSharedT()
const mayUpdate = computed(() => !props.provider.newer.linked && Boolean(getActivePinia()) && useAuthStore().mayChangeHost)
const text = computed(() => {
  const { newer, listed } = props.provider
  const values = { package: props.provider.package, installed: newer.installed, version: newer.version }
  if (newer.linked) return t("switcher.older.linked", values)
  if (listed) return t(newer.version ? "switcher.older" : "switcher.older.state", values)
  return t(newer.version ? "switcher.older.noList" : "switcher.older.stateNoList", values)
})

function openLibrary() {
  emit("leave")
  useTabsStore().openTab({ kind: "catalog", id: "catalog", view: "installed" })
}
</script>
