<template>
  <el-dropdown trigger="click" @command="(command) => $emit('command', command)">
    <button type="button" class="kt-text-body px-2 py-0.5 rounded-lg border border-warm-300 dark:border-warm-700 hover:border-iolite hover:text-iolite" :aria-label="`${t('cluster.settings.headers.actions')}: ${nodeId}`" :data-control="`machine.menu:${nodeId}`" data-row-more :data-test="`machine-menu-${nodeId}`">
      <span class="i-carbon-overflow-menu-horizontal" />
    </button>
    <template #dropdown>
      <el-dropdown-menu>
        <el-dropdown-item v-if="away" command="remove" :data-test="`machine-remove-${nodeId}`">
          <span class="i-carbon-close mr-1 mt-1.5 self-start shrink-0" />
          <span class="w-52 whitespace-normal">
            {{ t("cluster.settings.remove") }}
            <span class="block mb-1 kt-text-caption leading-snug text-warm-500" data-test="remove-note">{{ t(disconnected ? "cluster.settings.removeNoteParted" : "cluster.settings.removeNote") }}</span>
          </span>
        </el-dropdown-item>
        <el-dropdown-item v-if="!away" command="disconnect" data-control="machine.disconnect">
          <span class="i-carbon-logout mr-1 mt-1.5 self-start shrink-0" />
          <span class="w-52 whitespace-normal">
            {{ t("cluster.settings.disconnect") }}
            <span class="block mb-1 kt-text-caption leading-snug text-warm-500" data-test="disconnect-note">{{ t(older ? "cluster.settings.disconnectNoteOlder" : "cluster.settings.disconnectNote") }}</span>
          </span>
        </el-dropdown-item>
        <el-dropdown-item v-if="!away" command="block" data-control="machine.block" class="text-coral">
          <span class="i-carbon-block-storage mr-1 mt-1.5 self-start shrink-0" />
          <span class="w-52 whitespace-normal">
            {{ t("cluster.settings.block") }}
            <span class="block mb-1 kt-text-caption leading-snug text-warm-500" data-test="block-note">{{ t("cluster.settings.blockNote") }}</span>
          </span>
        </el-dropdown-item>
      </el-dropdown-menu>
    </template>
  </el-dropdown>
</template>

<script setup>
import { useI18n } from "@/platform/i18n/i18n"

/**
 * What can be done with a machine, emitted as `command`: `disconnect` or `block` a connected one, `remove` one that
 * is `away`. `older`: it is too old to stay off; `disconnected`: the user disconnected it here.
 */
defineProps({
  nodeId: { type: String, required: true },
  away: { type: Boolean, default: false },
  older: { type: Boolean, default: false },
  disconnected: { type: Boolean, default: false },
})
defineEmits(["command"])

const { t } = useI18n()
</script>
