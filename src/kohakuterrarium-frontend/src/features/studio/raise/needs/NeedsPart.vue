<template>
  <section v-if="needs.length" class="kt-v2-line border-t px-4 py-3 flex flex-col gap-2" data-test="needs-part">
    <h3 class="flex items-center gap-2 kt-text-caption font-normal text-warm-500"><span class="i-carbon-password shrink-0" aria-hidden="true" />{{ t("raise.needs.part") }}</h3>
    <div v-for="need in needs" :key="need.name" class="flex flex-col gap-2">
      <div v-if="open !== need.name" class="flex items-center gap-2 kt-text-caption">
        <span class="flex-1 min-w-0 font-mono text-warm-700 dark:text-warm-200 [overflow-wrap:anywhere]">{{ need.name }}</span>
        <span class="shrink-0 text-warm-500">{{ t(STATES[need.given] || "raise.needs.missing") }}</span>
        <template v-if="need.given && auth.mayChangeHost">
          <button type="button" class="kt-tap-around shrink-0 text-iolite dark:text-iolite-light hover:underline" :data-test="`needs-change-${need.name}`" @click="open = need.name">{{ t("raise.needs.change") }}</button>
          <button v-if="need.given === 'kt'" type="button" class="kt-tap-around shrink-0 text-iolite dark:text-iolite-light hover:underline" :data-test="`needs-forget-${need.name}`" @click="forget(need.name)">{{ t("raise.needs.forget") }}</button>
        </template>
      </div>
      <NeedsForm v-if="open === need.name" :needs="[need]" :give="give" @given="open = ''"
        ><KButton size="sm" variant="ghost" @click="open = ''">{{ t("common.cancel") }}</KButton></NeedsForm
      >
    </div>
    <p v-if="error" class="kt-text-caption text-coral" role="alert">{{ error }}</p>
  </section>
</template>

<script setup>
import { ref } from "vue"

import KButton from "@/features/studio/common/KButton.vue"
import NeedsForm from "@/features/studio/raise/needs/NeedsForm.vue"
import { useAuthStore } from "@/platform/hosts/auth"
import { useI18n } from "@/platform/i18n/i18n"

/** Beside the conversations: what the creature needs from the user, whether it has it, and changing that. */
const props = defineProps({
  /** `[{name, secret, given}]`; `given` is "", "kt" or "environment". */
  needs: { type: Array, default: () => [] },
  give: { type: Function, required: true },
})

const STATES = { kt: "raise.needs.given", environment: "raise.needs.environment" }

const { t } = useI18n()
const auth = useAuthStore()
const open = ref("")
const error = ref("")

async function forget(name) {
  error.value = ""
  try {
    await props.give({ [name]: "" })
  } catch (err) {
    error.value = err?.message || String(err)
  }
}
</script>
