<template>
  <div class="flex flex-col items-start gap-2 mt-1.5 mb-1.5">
    <span class="chip-amber" data-experimental>{{ t("computer.experimental") }}</span>
    <details v-if="place.status !== 'not_here'" class="kt-text-caption text-warm-600 dark:text-warm-300" :open="place.status === 'can_set_up'" data-test="seat-facts">
      <summary class="cursor-pointer select-none text-warm-500 hover:text-warm-700 dark:hover:text-warm-200">{{ t("computer.seat.facts") }}</summary>
      <ul class="m-0 mt-1.5 pl-4 list-disc flex flex-col gap-1">
        <li v-for="fact in FACTS" :key="fact">{{ t(`computer.seat.fact.${fact}`) }}</li>
      </ul>
    </details>
    <p v-for="card in cards" :key="card.program" class="m-0 kt-text-caption text-amber-shadow dark:text-amber-light" role="status" data-test="seat-card">{{ t("computer.seat.card", card) }}</p>
    <div v-if="place.controls?.stopped" class="flex flex-wrap items-center gap-x-3 gap-y-2 kt-text-caption text-amber-shadow dark:text-amber-light" role="status" data-test="seat-stopped">
      <span>{{ t("computer.seat.stopped") }}</span>
      <KButton size="sm" :disabled="busy" data-control="seat.go-on" @click="$emit('control', 'stopped', false)">{{ t("computer.seat.goOn") }}</KButton>
    </div>
    <div v-if="place.controls?.open" class="flex flex-wrap items-center gap-x-4 gap-y-2" data-test="seat-controls">
      <label class="flex items-center gap-2 kt-text-caption text-warm-600 dark:text-warm-300">
        <el-switch size="small" :model-value="!place.controls.muted" :disabled="busy" :aria-label="t('computer.seat.sound')" data-control="seat.sound" @change="$emit('control', 'muted', !$event)" />
        {{ t("computer.seat.sound") }}
      </label>
      <el-popconfirm :title="t('computer.seat.signOut.confirm')" width="280" @confirm="$emit('control', 'open', false)">
        <template #reference>
          <KButton size="sm" :disabled="busy" data-control="seat.sign-out">{{ t("computer.seat.signOut") }}</KButton>
        </template>
      </el-popconfirm>
    </div>
  </div>
</template>

<script setup>
import { computed } from "vue"

import KButton from "@/design/ActionButton.vue"
import { useI18n } from "@/platform/i18n/i18n"

/** What only the second Windows seat has: what to know before opening it, its sound, and its end. */
const props = defineProps({ place: { type: Object, required: true }, busy: { type: Boolean, default: false } })
defineEmits(["control"])

const FACTS = ["account", "administrator", "password", "one", "startup"]

const { t } = useI18n()
const cards = computed(() => (props.place.controls?.cards || []).map((card) => ({ ...card, program: card.program.replace(/\.exe$/i, "") })))
</script>
