<template>
  <p v-if="machines" class="m-0 shrink-0 px-3 py-1.5 kt-text-caption leading-relaxed text-warm-500" role="status" data-test="drives-away">{{ t("widget.drives.away", { machine: machines }) }}</p>
</template>

<script setup>
import { useSessionV2 } from "@/features/session/model/sessionContext"
import { machinesAway } from "@/features/session/model/widgets/machinesAway"
import { useV2T } from "@/features/session/model/v2Strings"

/** One line over a list of drives while a machine of the session, which alone has its drives, is away. */
const { chat } = useSessionV2()
const t = useV2T()
const machines = machinesAway(chat)
</script>
