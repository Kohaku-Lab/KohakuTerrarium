<template>
  <div class="flex flex-col items-start gap-2 mt-1.5 mb-1.5">
    <span class="chip-amber" data-experimental>{{ t("computer.experimental") }}</span>
    <PlaceFacts :facts="FACTS.map((fact) => t(`computer.mac.fact.${fact}`))" />
    <div v-if="missing.length" class="self-stretch flex flex-col gap-2" data-test="mac-permissions">
      <p class="m-0 kt-text-caption text-warm-600 dark:text-warm-300">{{ t("computer.mac.allow", { app }) }}</p>
      <div v-for="name in PERMISSIONS" :key="name" class="flex flex-wrap items-center gap-x-3 gap-y-1.5" :data-permission="name">
        <span class="kt-text-caption text-warm-700 dark:text-warm-200">{{ t(`computer.mac.${name}`) }}, {{ t(`computer.mac.${name}.for`) }}</span>
        <span class="kt-text-caption" :class="place.controls[name] ? 'text-aquamarine' : 'text-amber-shadow dark:text-amber-light'" role="status">{{ t(place.controls[name] ? "computer.mac.on" : "computer.mac.off") }}</span>
        <KButton v-if="!place.controls[name]" size="sm" :disabled="busy" :data-control="`mac.allow:${name}`" @click="$emit('control', name, true)">{{ t("computer.mac.open") }}</KButton>
      </div>
      <p class="m-0 kt-text-caption text-warm-500">{{ t("computer.mac.again", { app }) }}</p>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import KButton from "@/design/ActionButton.vue"
import PlaceFacts from "@/features/settings/computer/PlaceFacts.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** What only the programs of a Mac have: the two switches of macOS that let creatures work in them. */
const props = defineProps({ place: { type: Object, required: true }, busy: { type: Boolean, default: false } })
defineEmits(["control"])

const FACTS = ["tried", "programs", "yours", "sound", "unsaved"]
const PERMISSIONS = ["accessibility", "screen"]

const { t } = useI18n()
const app = computed(() => props.place.controls?.app || "KohakuTerrarium")
const missing = computed(() => (props.place.reason === "permissions_missing" && props.place.controls ? PERMISSIONS.filter((name) => !props.place.controls[name]) : []))
</script>
