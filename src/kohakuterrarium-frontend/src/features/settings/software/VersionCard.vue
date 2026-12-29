<template>
  <section data-place="version" class="kt-v2-card p-4 flex flex-col gap-4" data-test="software-version-card">
    <div class="flex items-center gap-4 min-w-0">
      <BrandMark :size="56" class="tight:w-11 tight:h-11" />
      <div class="flex-1 min-w-0">
        <div class="flex items-center gap-2 flex-wrap">
          <h3 class="kt-text-h2 font-semibold text-warm-800 dark:text-warm-100">KohakuTerrarium</h3>
          <span v-if="update.managed.value" class="chip-iolite" data-channel>{{ t(`software.channel.${update.channel.value}`) }}</span>
        </div>
        <div class="mt-0.5 font-mono kt-text-body text-iolite dark:text-iolite-light break-all" data-version>{{ version }}</div>
        <div v-if="meta" class="mt-0.5 flex flex-wrap items-center gap-x-2 kt-text-caption text-warm-500">
          <span v-for="part in meta" :key="part">{{ part }}</span>
        </div>
      </div>
    </div>

    <div v-if="auth.mayChangeHost" class="kt-v2-line border-t pt-3 flex items-center gap-3 flex-wrap" :data-status="update.status.value">
      <span :class="[statusIcon, statusTone]" class="kt-text-title shrink-0" />
      <div class="flex-1 min-w-48">
        <div class="kt-text-body text-warm-800 dark:text-warm-100" :class="(update.managed.value || waiting) && 'font-medium'">{{ statusText }}</div>
        <div v-if="checkedText" class="kt-text-caption text-warm-500">{{ checkedText }}</div>
      </div>
      <div v-if="update.managed.value || waiting" class="flex items-center gap-2 flex-wrap">
        <KButton v-if="waiting && restart" variant="primary" size="sm" :disabled="asking" data-action="restart" @click="restart">{{ t("replaced.restart") }}</KButton>
        <KButton v-if="update.status.value === 'available'" variant="primary" size="sm" :disabled="update.busy.value || update.progress.running" data-action="update" @click="update.startUpdate()">{{ updateLabel }}</KButton>
        <KButton v-if="!waiting" size="sm" :disabled="update.busy.value" data-action="check" @click="update.checkNow()"><span v-if="update.busy.value" class="i-carbon-renew animate-spin" />{{ t("software.action.check") }}</KButton>
        <KButton v-if="update.canRollback.value" size="sm" variant="ghost" data-action="rollback" @click="update.rollBack()">{{ t(staysWithIt ? "software.action.stay" : "software.action.rollback", { version: update.previous.value.version }) }}</KButton>
      </div>
      <KButton v-else-if="update.state.package" size="sm" :disabled="update.busy.value" data-action="check" @click="update.checkNow()"><span v-if="update.busy.value" class="i-carbon-renew animate-spin" />{{ t("software.action.check") }}</KButton>
    </div>

    <div v-if="auth.mayChangeHost && waiting && update.returns.value" class="flex items-center gap-3 flex-wrap" data-returns>
      <p class="flex-1 min-w-48 kt-text-body text-warm-700 dark:text-warm-200">{{ t("software.returns", { version: update.returns.value }) }}</p>
      <KButton size="sm" :disabled="update.busy.value" data-action="notify" @click="update.edit({ updateMode: 'notify-on-launch' })">{{ t("software.mode.notify-on-launch") }}</KButton>
    </div>

    <p v-if="auth.mayChangeHost && update.canRollback.value && update.previous.value.older_sessions" class="kt-text-caption text-warm-500" data-older-sessions>{{ t("software.rollback.older", { version: update.previous.value.version, current: version }) }}</p>
    <p v-if="auth.mayChangeHost && update.canRollback.value && update.previous.value.unlimited_accounts" class="kt-text-caption text-warm-500" data-unlimited-accounts>{{ t("software.rollback.unlimited", { version: update.previous.value.version, count: update.previous.value.unlimited_accounts }) }}</p>

    <div v-if="update.status.value === 'reinstall' && auth.mayChangeHost" class="flex flex-col gap-1" data-reinstall>
      <p class="kt-text-caption text-warm-500">{{ t("software.reinstall.how") }}</p>
      <a :href="update.probe.site" target="_blank" rel="noopener noreferrer" class="kt-text-caption text-iolite dark:text-iolite-light break-all">{{ update.probe.site }}</a>
    </div>

    <div v-if="update.state.package && auth.mayChangeHost" class="flex flex-col gap-2" data-package>
      <template v-if="update.state.package.add_source">
        <p class="kt-text-caption text-warm-500">{{ t("software.package.noSource", { manager: update.state.package.manager }) }}</p>
        <CommandLine :command="update.state.package.add_source" data-add-source />
      </template>
      <p class="kt-text-caption text-warm-500" data-updated-by>{{ updatedBy }}</p>
      <CommandLine v-if="update.state.package.update" :command="update.state.package.update" data-update-command />
    </div>
  </section>
</template>

<script setup>
import { computed } from "vue"

import BrandMark from "@/design/marks/BrandMark.vue"
import KButton from "@/design/ActionButton.vue"
import { useInstalledNext } from "@/features/update/installedNext"
import CommandLine from "@/features/accounts/hosts/fields/CommandLine.vue"
import { useAuthStore } from "@/platform/hosts/auth"
import { dateText } from "@/platform/time/dateText"
import { useI18n } from "@/platform/i18n/i18n"

const auth = useAuthStore()

const props = defineProps({
  update: { type: Object, required: true },
  diagnostics: { type: Object, default: null },
})

const { t } = useI18n()
const { replaced, asking, restart } = useInstalledNext()

/** Whether another KT is installed and starts next; this one runs until then. */
const waiting = computed(() => props.update.status.value === "waiting")
/** Whether the version to go back to is the one that still runs. */
const staysWithIt = computed(() => waiting.value && props.update.previous.value.version === props.diagnostics?.version)

/** The release this server runs from; a checkout may share its home with one that it is not. */
const release = computed(() => (!waiting.value && (props.update.managed.value || props.update.state.package || !props.diagnostics) ? props.update.state.active : null))
const version = computed(() => release.value?.version || props.diagnostics?.version || "—")

const meta = computed(() => {
  const parts = []
  if (props.update.state.platform) parts.push(props.update.state.platform)
  if (release.value?.build_id) parts.push(t("software.build", { id: release.value.build_id }))
  return parts
})

const statusIcon = computed(() => ({ waiting: "i-carbon-renew", current: "i-carbon-checkmark-filled", available: "i-carbon-upgrade", reinstall: "i-carbon-upgrade", unknown: "i-carbon-help", unmanaged: "i-carbon-information", container: "i-carbon-information" })[props.update.status.value])
const statusTone = computed(() => ({ waiting: "text-iolite dark:text-iolite-light", current: "text-aquamarine", available: "text-iolite dark:text-iolite-light", reinstall: "text-iolite dark:text-iolite-light" })[props.update.status.value] || "text-warm-400")

const statusText = computed(() => {
  switch (props.update.status.value) {
    case "waiting":
      return replaced.value.harmed ? t("replaced.harmed") : t("replaced.newer", { version: replaced.value.version })
    case "current":
      return t("software.status.current")
    case "available":
      return t("software.status.available", { version: props.update.target.value })
    case "reinstall":
      return t("software.status.reinstall", { version: props.update.probe.reinstall })
    case "container":
      return t("software.status.container")
    case "unmanaged":
      return t(props.diagnostics?.install_kind === "phone" ? "phonePrograms.update" : "software.status.unmanaged")
    default:
      return t("software.status.unknown")
  }
})

const updatedBy = computed(() => {
  const { manager, update: command } = props.update.state.package
  if (!manager) return t("software.package.external")
  return t(command ? "software.package.updates" : "software.package.managed", { manager })
})

const checkedText = computed(() => {
  const at = props.update.checkedAt.value
  if (!at || ["waiting", "unmanaged", "container"].includes(props.update.status.value)) return ""
  const date = new Date(at)
  return Number.isNaN(date.getTime()) ? "" : t("software.status.checked", { time: dateText(date) })
})

const updateLabel = computed(() => (props.update.form.pinned ? t("software.action.install", { version: props.update.form.pinned }) : t("software.action.update", { version: props.update.target.value })))
</script>
