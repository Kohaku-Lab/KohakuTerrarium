<template>
  <div class="history-page kt-tap kt-v2 kt-v2-canvas h-full overflow-y-auto" data-test="history" @keydown.escape="choosing = false">
    <div class="max-w-5xl mx-auto px-4 sm:px-6 py-5 flex flex-col gap-3">
      <header class="flex items-center gap-3 flex-wrap">
        <h1 class="kt-text-title font-semibold text-warm-800 dark:text-warm-100">{{ t("lab.history.title") }}</h1>
        <span v-if="total" class="kt-text-caption font-mono text-warm-500">{{ total }}</span>
        <span class="flex-1" />
        <label v-if="cluster.showPickers" class="flex items-center gap-2 kt-text-body text-warm-500">
          {{ t("lab.history.resumeOn") }}
          <el-select v-model="resumeOn" :placeholder="t('lab.history.lastRan')" size="small" class="!w-40" data-test="history-resume-on">
            <el-option value="" :label="t('lab.history.lastRan')" />
            <el-option v-for="s in cluster.sites" :key="s.nodeId" :value="s.nodeId" :label="machineName(s.nodeId, t)" />
          </el-select>
        </label>
        <button v-if="deleted.count || showDeleted" type="button" :class="[GHOST, showDeleted ? '!border-iolite !text-iolite' : '']" :aria-pressed="showDeleted" data-control="history.deleted" data-test="history-deleted" @click="showDeleted = !showDeleted">
          <span class="i-carbon-trash-can" /><span class="history-word">{{ t("recentlyDeleted.title") }}</span>
        </button>
        <button type="button" :class="GHOST" data-test="history-import" @click="importFile()">
          <span class="i-carbon-document-import" /><span class="history-word">{{ t("history.openFile") }}</span>
        </button>
        <button type="button" :class="[GHOST, choosing ? '!border-iolite !text-iolite' : '']" :aria-pressed="choosing" :disabled="showDeleted" data-control="history.choose" data-test="history-choose" @click="choosing = !choosing">
          <span class="i-carbon-checkbox-checked" /><span class="history-word">{{ t("history.choose") }}</span>
        </button>
        <button type="button" :class="GHOST" :disabled="loading" :title="t('lab.history.refresh')" data-test="history-refresh" @click="fetchSessions(true)"><span class="i-carbon-renew" :class="loading ? 'animate-spin' : ''" /></button>
      </header>

      <RecentlyDeleted v-if="showDeleted" @restored="fetchSessions(true, true)" />
      <template v-else>
        <div class="flex items-center gap-2 flex-wrap">
          <div class="kt-v2-edge kt-v2-card !rounded-lg flex items-center gap-2 px-3 h-8 flex-1 min-w-40 focus-within:!border-iolite">
            <span class="i-carbon-search text-warm-400" />
            <input v-model="search" class="flex-1 min-w-0 bg-transparent border-none outline-none kt-text-body text-warm-800 dark:text-warm-100 placeholder:text-warm-500" :placeholder="t('history.search')" :title="t('sessions.searchPlaceholder')" data-test="history-search" data-control="history.search" @keydown.escape="search = ''" />
          </div>
          <Segments v-model="sort" :options="sorts.map((one) => ({ id: one.value, label: t(one.label) }))" :label="t('sessions.sortBy')" test-id="history-sort" />
          <el-select v-model="project" :placeholder="t('lab.history.allProjects')" size="small" placement="bottom-end" class="history-project !w-38" :aria-label="t('lab.history.project')" data-test="history-project">
            <el-option value="" :label="t('lab.history.allProjects')" />
            <el-option v-for="p in projectOptions" :key="p.id" :value="p.id" :label="p.name" />
            <el-option :value="NO_PROJECT" :label="t('lab.history.noProject')" />
          </el-select>
          <el-select v-model="month" :placeholder="t('history.anyTime')" size="small" placement="bottom-end" class="history-project !w-32" :aria-label="t('history.month')" data-test="history-month">
            <el-option value="" :label="t('history.anyTime')" />
            <el-option v-for="m in months" :key="m.value" :value="m.value" :label="m.label" />
          </el-select>
          <el-select v-if="creatures.length > 1 || creature" v-model="creature" filterable :placeholder="t('history.anyCreature')" size="small" placement="bottom-end" class="history-project !w-34" :aria-label="t('history.creature')" data-test="history-creature">
            <el-option value="" :label="t('history.anyCreature')" />
            <el-option v-for="c in creatures" :key="c.name" :value="c.name" :label="c.name" />
          </el-select>
          <button type="button" :class="[GHOST, grouped ? '!border-iolite !text-iolite' : '']" :aria-pressed="grouped" :title="t('lab.history.groupByProject')" data-test="history-group" @click="grouped = !grouped">
            <span class="i-carbon-folders" /><span v-if="!filtered || !(away || showAway)" class="history-word">{{ t("lab.history.groupByProject") }}</span>
          </button>
          <button v-if="away || showAway" type="button" :class="[GHOST, showAway ? '!border-iolite !text-iolite' : '']" :aria-pressed="showAway" :title="t(showAway ? 'marks.stopShowing' : 'marks.show')" data-control="history.hidden" data-test="history-show-hidden" @click="showAway = !showAway">
            <span class="i-carbon-archive" /><span v-if="!showAway" class="kt-text-caption tabular-nums">{{ away }}</span>
          </button>
        </div>

        <div v-if="choosing" class="kt-v2-edge kt-v2-panel sticky top-0 z-10 rounded-lg border shadow-md pl-4 pr-2 py-2 flex items-center gap-2 kt-text-body text-warm-700 dark:text-warm-200" role="toolbar" :aria-label="t('history.choose')" data-test="history-choosing">
          <label class="flex-1 min-w-0 flex items-center gap-3 cursor-pointer select-none tabular-nums"><input type="checkbox" :class="BOX" :checked="all" :indeterminate="chosen.length > 0 && !all" data-test="history-choose-all" @change="toggleAll" />{{ t("history.chosen", { n: chosen.length }) }}</label>
          <button type="button" :class="GHOST" :disabled="!chosen.length || !!deleting" data-test="history-delete-chosen" @click="deleteChosen()"><span :class="deleting ? 'i-carbon-renew animate-spin' : 'i-carbon-trash-can text-coral'" />{{ deleting ? `${deleting.done} / ${deleting.total}` : t("common.delete") }}</button>
          <button v-for="one in marking" :key="one.id" type="button" :class="GHOST" :disabled="!chosen.length || !!deleting" :data-test="`history-${one.id}-chosen`" @click="setMark(one.id)"><span :class="one.icon" />{{ t(one.text) }}</button>
          <button type="button" :class="GHOST" :disabled="!!deleting" data-test="history-choose-end" @click="choosing = false">{{ t("history.chooseEnd") }}</button>
        </div>
        <p v-if="unread" class="m-0 flex items-center gap-1.5 kt-text-caption text-warm-500 tabular-nums" role="status" data-test="history-unread"><span v-if="reading" class="i-carbon-circle-dash animate-spin" />{{ t(reading ? "history.searchingOn" : "history.notSearched", { n: unread }) }}</p>

        <TeamsHere v-if="teamsHere.length" :teams="teamsHere" class="kt-v2-card overflow-hidden" />
        <div v-if="error" class="kt-v2-card p-6 text-center flex flex-col items-center gap-2" role="alert">
          <span class="kt-text-body text-warm-700 dark:text-warm-200">{{ t("sessions.failedTitle") }}</span>
          <span class="kt-text-caption text-warm-500">{{ error }}</span>
          <button type="button" :class="GHOST" @click="fetchSessions(true)"><span class="i-carbon-renew" />{{ t("common.retry") }}</button>
        </div>
        <div v-else-if="loading && !rows.length" class="kt-v2-card p-8 text-center kt-text-body text-warm-500 tabular-nums" data-test="history-loading">{{ line }}</div>
        <div v-else-if="!rows.length && (away || !teamsHere.length)" class="kt-v2-card p-8 text-center flex flex-col gap-1" data-test="history-empty">
          <span class="kt-text-body text-warm-600 dark:text-warm-300">{{ reading ? line : filtered ? t("sessions.noMatch", { query: search }) : narrowed ? t("history.noneHere") : away ? t("marks.count", { n: away }) : project ? t("lab.history.projectEmpty") : t("sessions.noSaved") }}</span>
          <span v-if="filtered && !reading && !unread" class="kt-text-caption text-warm-500" data-test="history-covers">{{ t("find.covers") }}</span>
          <span v-if="filtered && !reading && away" class="kt-text-caption text-warm-500 tabular-nums" data-test="history-away">{{ t("marks.count", { n: away }) }}</span>
          <button v-if="narrowed || (filtered && project)" type="button" class="self-center kt-tap-around kt-text-body text-iolite dark:text-iolite-light hover:underline" data-test="history-everywhere" @click="everywhere">{{ t("history.everywhere") }}</button>
          <span v-if="!filtered && !project && !narrowed && !away" class="kt-text-caption text-warm-500">{{ t("sessions.noSavedHint") }}</span>
        </div>

        <ul v-else-if="rows.length" class="history-list kt-v2-card !p-0 overflow-hidden" :class="loading ? 'opacity-60' : ''">
          <template v-for="{ key: entryKey, head, row: r } in entries" :key="entryKey">
            <li v-if="head" class="kt-v2-line border-b flex items-center gap-2 px-4 py-1.5 bg-warm-100/60 dark:bg-warm-800/40 kt-text-micro text-warm-600 dark:text-warm-300" :data-test="`history-group-${head.id || NO_PROJECT}`">
              <span :class="head.id ? 'i-carbon-folder' : 'i-carbon-document-blank'" class="shrink-0" />
              <span class="truncate font-medium">{{ head.id ? head.name || head.id : t("lab.history.noProject") }}</span>
              <span class="font-mono text-warm-500">{{ head.rows.length }}</span>
            </li>
            <li v-else class="kt-v2-line border-b last:border-b-0 history-row grid items-center gap-x-3 px-4 py-2.5 hover:bg-warm-200/60 dark:hover:bg-warm-800/40" :class="choosing ? ['cursor-pointer select-none', isChosen(r) ? 'bg-iolite/10 dark:bg-iolite/20' : ''] : ''" :data-test="`history-row-${r.key}`" @contextmenu="openRowMenu" @click="choosing && pick(r, $event.shiftKey)">
              <input v-if="choosing" type="checkbox" :class="BOX" class="mx-0.5" :checked="isChosen(r)" :aria-label="r.label" data-test="history-pick" @click.stop="pick(r, $event.shiftKey)" />
              <span v-else-if="r.damage" class="i-carbon-warning-alt mx-0.5" :class="r.damage === 'unreadable' ? 'text-coral' : 'text-amber'" />
              <button v-else type="button" class="w-5 h-5 flex items-center justify-center rounded text-warm-500 hover:text-iolite hover:bg-iolite/10" :aria-expanded="expanded.has(r.key)" :title="expanded.has(r.key) ? t('lab.history.hideQuote') : t('lab.history.showQuote')" :aria-describedby="`history-label-${r.key}`" data-test="history-expand" @click="toggle(r.key)">
                <span :class="expanded.has(r.key) ? 'i-carbon-chevron-down' : 'i-carbon-chevron-right'" />
              </button>
              <div class="min-w-0" :class="choosing ? 'pointer-events-none' : ''">
                <div class="history-head flex items-center gap-x-2 gap-y-0.5 min-w-0">
                  <span :id="`history-label-${r.key}`" class="history-label kt-text-body font-medium text-warm-800 dark:text-warm-100" :title="r.label" data-test="history-label">{{ r.label }}</span>
                  <span v-if="r.pinned" class="i-carbon-pin-filled shrink-0 kt-text-micro text-warm-500" role="img" :aria-label="t('marks.pinned')" :title="t('marks.pinned')" data-test="history-pinned" />
                  <span v-if="r.hidden" class="shrink-0 kt-text-micro px-1.5 rounded bg-warm-500/10 text-warm-600 dark:text-warm-300" data-test="history-hidden">{{ t("marks.hidden") }}</span>
                  <span v-if="r.status && !r.damage" class="shrink-0 kt-text-micro px-1.5 rounded flex items-center gap-1" :class="STATUS_CHIP[r.status]" :title="statusHint(r, t)" :data-test="`history-status-${r.status}`"
                    ><span class="shrink-0 w-1.5 h-1.5 rounded-full bg-current" /><span class="truncate max-w-40">{{ statusText(r, t) }}</span></span
                  >
                  <span v-if="r.status === 'running' && awayOn(r)" class="shrink-0 max-w-40 truncate kt-text-micro px-1.5 rounded" :class="STATUS_CHIP.away" :title="awayOn(r)" data-test="history-part-away">{{ t("lab.history.status.awayOn", { machine: awayOn(r) }) }}</span>
                  <span v-if="r.gemId" class="shrink-0 kt-text-micro px-1.5 rounded bg-iolite/10 text-iolite dark:text-iolite-light" data-test="history-gem">Gems</span>
                  <span v-if="r.studio" class="shrink-0 max-w-56 truncate kt-text-micro px-1.5 rounded bg-iolite/10 text-iolite dark:text-iolite-light" :title="t(`history.studio.${r.studio.part}`, { name: r.studio.creature })" data-test="history-studio">Studio · {{ r.studio.creature }}</span>
                  <span v-if="r.startedBy" class="shrink-0 max-w-40 truncate kt-text-micro px-1.5 rounded bg-taaffeite/10 text-taaffeite-shadow dark:text-taaffeite-light" :title="t('symbionts.startedBy', { name: r.startedBy })" data-test="history-started-by">{{ t("symbionts.startedBy", { name: r.startedBy }) }}</span>
                  <span v-if="r.givenBy" class="shrink-0 max-w-40 truncate kt-text-micro px-1.5 rounded bg-taaffeite/10 text-taaffeite-shadow dark:text-taaffeite-light" :title="t('give.from', { name: r.givenBy })" data-test="history-given-by">{{ t("give.from", { name: r.givenBy }) }}</span>
                  <span v-if="r.chip" class="shrink-0 kt-v2-edge max-w-40 truncate kt-text-micro px-1.5 rounded border font-mono text-warm-500" :title="r.chip" data-test="history-chip">{{ r.chip }}</span>
                  <KeptFromChip v-if="r.keptFrom" :machine="r.keptFrom" />
                  <span v-else-if="r.forkedFrom" class="shrink-0 kt-text-micro px-1.5 rounded bg-iolite/10 text-iolite dark:text-iolite-light" :title="r.forkedFrom">{{ t("lab.history.fork") }}</span>
                  <span v-if="r.forks" class="shrink-0 kt-text-micro px-1.5 rounded bg-aquamarine/10 text-aquamarine-shadow dark:text-aquamarine-light">{{ t("lab.history.forks", { n: r.forks }) }}</span>
                </div>
                <p v-if="r.damage" class="m-0 kt-text-caption" :class="r.damage === 'unreadable' ? 'text-coral-shadow dark:text-coral-light' : 'text-amber-shadow dark:text-amber-light'" data-test="history-damage">{{ t(`history.damage.${r.damage}`) }}</p>
                <SaidHere v-else-if="r.said" class="kt-text-caption text-warm-600 dark:text-warm-300 line-clamp-2" :text="r.said" :search="search" />
                <div v-else-if="r.line || r.failed" class="kt-text-caption text-warm-600 dark:text-warm-300 truncate" :title="r.line" data-test="history-line">
                  {{ r.line }}<span v-if="r.line === r.summary && r.summaryFrom" class="kt-text-caption text-warm-400"> · {{ t(`lab.history.summary.${r.summaryFrom}`) }}</span
                  ><span v-if="r.failed" class="text-coral" data-test="history-failed">{{ r.line ? " · " : "" }}{{ t("history.failed") }}</span>
                </div>
                <div class="flex items-center gap-1.5 min-w-0 kt-text-caption text-warm-500">
                  <span v-for="(fact, i) in factsOf(r)" :key="fact.id" class="shrink-0" :data-test="`history-${fact.id}`"
                    >{{ i ? "· " : "" }}<span>{{ fact.text }}</span></span
                  >
                  <button v-if="r.projectName" type="button" class="kt-tap-around kt-v2-edge min-w-0 max-w-48 flex items-center gap-1 px-1.5 rounded border hover:border-iolite/50 hover:text-iolite" :title="r.pwd || r.projectName" data-test="history-project-chip" @click="project = r.projectId">
                    <span class="i-carbon-folder shrink-0" /><span class="truncate">{{ r.projectName }}</span>
                  </button>
                  <span v-else-if="r.pwdName" class="truncate" :title="r.pwd">{{ factsOf(r).length ? "· " : "" }}{{ r.pwdName }}</span>
                </div>
                <ReturnFailed v-for="why in r.notBack" :key="why.path" class="mt-1" :failed="why" @done="fetchSessions(false, true)">
                  <p v-if="why.who" class="m-0 kt-text-caption font-medium text-warm-700 dark:text-warm-200">{{ why.who }}</p>
                </ReturnFailed>
                <p v-if="takeoverOf(r)" class="m-0 mt-1 kt-text-caption text-warm-500" data-test="history-takeover">{{ takeoverOf(r) }}</p>
              </div>
              <span class="history-when kt-text-caption text-warm-500 tabular-nums" data-test="history-when" :title="r.lastActive">{{ whenLabel(r.lastActive, t) }}</span>
              <div v-if="!choosing" class="history-actions flex items-center gap-1.5">
                <button v-if="r.damage" type="button" :class="GHOST" :title="t('history.damage.download')" data-test="history-download" @click="act('download', r)">
                  <span class="i-carbon-download" /><span class="history-word">{{ t("history.damage.download") }}</span>
                </button>
                <button v-else type="button" :class="GHOST" :aria-label="`${t('common.view')}: ${r.label}`" data-test="history-view" @click="act('view', r)">
                  <span class="i-carbon-view" /><span class="history-word">{{ t("common.view") }}</span>
                </button>
                <button v-if="r.damage !== 'unreadable'" type="button" class="!text-iolite dark:!text-iolite-light" :class="[GHOST, resuming && resuming !== r.key ? 'opacity-50' : '']" :disabled="!!resuming" data-test="history-resume" :aria-describedby="`history-label-${r.key}`" @click="act('resume', r)"><span :class="resuming === r.key ? 'i-carbon-renew animate-spin' : r.live ? 'i-carbon-chat' : 'i-carbon-play'" />{{ resuming === r.key ? resumeLabel(t, resuming) : t(r.live ? "common.open" : "common.resume") }}</button>
                <button v-if="r.damage" type="button" :class="GHOST" data-test="history-delete" @click="act('delete', r)"><span class="i-carbon-trash-can text-coral" />{{ t("common.delete") }}</button>
                <el-dropdown v-else trigger="click" :persistent="false" :popper-options="WITHIN_THE_WINDOW" @command="(command) => act(command, r)">
                  <button type="button" :class="GHOST" :title="t('common.more')" :aria-label="`${t('common.more')}: ${r.label}`" :data-control="`history.more:${r.key}`" data-row-more data-test="history-more"><span class="i-carbon-overflow-menu-horizontal" /></button>
                  <template #dropdown>
                    <el-dropdown-menu>
                      <el-dropdown-item command="resumeInspector" :disabled="!!resuming"><span class="i-carbon-radar mr-1" />{{ t(r.live ? "lab.history.openInspector" : "lab.history.resumeInspector") }}</el-dropdown-item>
                      <el-dropdown-item v-for="(one, i) in markEntries(r)" :key="one.id" :divided="!i" :command="one.id" :data-test="`history-act-${one.id}`"><span :class="one.icon" class="mr-1" />{{ t(one.text) }}</el-dropdown-item>
                      <el-dropdown-item divided command="rename"><span class="i-carbon-edit mr-1" />{{ t("lab.history.rename") }}</el-dropdown-item>
                      <el-dropdown-item command="editSummary"><span class="i-carbon-text-short-paragraph mr-1" />{{ t("lab.history.editSummary") }}</el-dropdown-item>
                      <el-dropdown-item command="regenerate"><span class="i-carbon-magic-wand mr-1" />{{ t("lab.history.regenerate") }}</el-dropdown-item>
                      <el-dropdown-item v-if="r.hasVectorIndex" command="rebuildEmbeddings"><span class="i-carbon-renew mr-1" />{{ t("sessions.rebuildEmbeddings") }}</el-dropdown-item>
                      <el-dropdown-item v-else command="buildEmbeddings"><span class="i-carbon-machine-learning-model mr-1" />{{ t("sessions.buildEmbeddings") }}</el-dropdown-item>
                      <el-dropdown-item v-for="(one, i) in EXPORTS" :key="one.id" :divided="!i" :command="one.id"><span :class="one.icon" class="mr-1" />{{ t(one.text) }}</el-dropdown-item>
                      <el-dropdown-item v-if="canGive()" divided command="give" data-control="history.give" data-test="history-give"><span class="i-carbon-share mr-1" />{{ t("give.action") }}</el-dropdown-item>
                      <el-dropdown-item divided command="delete" data-control="history.delete"><span class="i-carbon-trash-can mr-1 text-coral" />{{ t("common.delete") }}</el-dropdown-item>
                    </el-dropdown-menu>
                  </template>
                </el-dropdown>
              </div>
              <div v-if="expanded.has(r.key) && !r.damage" class="history-detail mt-2 mb-1 flex flex-col gap-2" data-test="history-detail">
                <HistoryQuote :session-key="r.key" :reload-key="r.lastActive" />
                <p v-if="r.migratedFrom" class="m-0 kt-text-caption text-warm-500">{{ t("lab.history.migrated") }}</p>
              </div>
            </li>
          </template>
        </ul>

        <footer v-if="total > PAGE" class="flex items-center justify-end gap-2 kt-text-caption text-warm-500">
          <span>{{ offset + 1 }}–{{ Math.min(offset + PAGE, total) }} / {{ total }}</span>
          <button type="button" :class="GHOST" :disabled="loading || offset === 0" data-test="history-prev" @click="page(-1)"><span class="i-carbon-chevron-left" />{{ t("sessions.prev") }}</button>
          <button type="button" :class="GHOST" :disabled="loading || offset + PAGE >= total" data-test="history-next" @click="page(1)">{{ t("sessions.next") }}<span class="i-carbon-chevron-right" /></button>
        </footer>
      </template>
    </div>
    <BuildEmbeddingsModal v-if="embeddings.row" v-model="embeddings.open" :session-name="embeddings.row.key" :rebuild="embeddings.rebuild" @completed="fetchSessions(true)" />
  </div>
</template>

<script setup>
import { computed, onMounted, ref, watch } from "vue"

import { openRowMenu } from "@/design/menu/rowMenu"
import Segments from "@/design/choice/Segments.vue"
import { canGive } from "@/features/canvas/giving/giveCopy"
import RecentlyDeleted from "@/features/history/list/deletion/RecentlyDeleted.vue"
import BuildEmbeddingsModal from "@/features/history/search/BuildEmbeddingsModal.vue"
import ReturnFailed from "@/features/cluster/away/ReturnFailed.vue"
import { machineName } from "@/state/machines/machineName"
import { useClusterStore } from "@/state/machines/cluster"
import HistoryQuote from "@/features/history/list/HistoryQuote.vue"
import { EXPORTS } from "@/features/history/list/exports"
import { markEntries } from "@/features/history/list/markEntries"
import KeptFromChip from "@/features/history/list/KeptFromChip.vue"
import { awayOn, groupByProject, machineText, whenLabel } from "@/state/sessions/saved/historyRows"
import SaidHere from "@/features/history/list/SaidHere.vue"
import { statusHint, statusText } from "@/features/history/list/statusText"
import { useRecentlyDeletedStore } from "@/state/sessions/saved/recentlyDeleted"
import { useIndexReading } from "@/state/sessions/saved/useIndexReading"
import { PAGE, useSavedSessions } from "@/features/history/list/useSavedSessions"
import TeamsHere from "@/features/history/list/TeamsHere.vue"
import { NO_PROJECT } from "@/state/sessions/projects/projects"
import { resumeLabel } from "@/platform/api/resumeProgress"
import { useI18n } from "@/platform/i18n/i18n"
import "@/platform/i18n/deletionTexts"

/**
 * Every saved session on the desktop: search, sort, narrow it to a project, a month or a
 * creature, then view its history or resume it
 * (on the machine it last ran on unless another is picked), or open it when it runs
 * already. Each row shows the name, status, one-line summary and shape; its chevron
 * quotes the latest exchanges, and one that did not come back after a restart says
 * why; one found by what was said in it shows that place. Also renames, edits or
 * regenerates the summary, builds search indexes, exports, takes in a session file, and pins,
 * archives and deletes, several at once too; those deleted lately stand on a list of their own, to bring them back. One whose file is damaged says so and offers its file and its deletion
 * instead. A project filter and a grouping by project live on the tab, so the
 * sidebar's "Show all" lands filtered and a reload keeps both.
 */
const props = defineProps({ tab: { type: Object, default: null } })
const GHOST = "kt-v2-edge kt-v2-panel h-8 px-2.5 rounded-lg border kt-text-body text-warm-700 dark:text-warm-200 hover:border-iolite/50 flex items-center justify-center gap-1.5 disabled:opacity-50"
const BOX = "shrink-0 w-4 h-4 rounded border-warm-300 dark:border-warm-600 accent-iolite cursor-pointer"
/** A menu taller than the room above and below its button is moved up beside it. */
const WITHIN_THE_WINDOW = {
  modifiers: [{ name: "preventOverflow", options: { altAxis: true, padding: 8 } }],
}
const STATUS_CHIP = {
  running: "bg-aquamarine/10 text-aquamarine-shadow dark:text-aquamarine-light",
  elsewhere: "bg-aquamarine/10 text-aquamarine-shadow dark:text-aquamarine-light",
  crashed: "bg-coral/10 text-coral-shadow dark:text-coral-light",
  shutdown: "bg-amber/10 text-amber-shadow dark:text-amber-light",
  away: "bg-warm-500/10 text-warm-600 dark:text-warm-300",
  coming: "bg-warm-500/10 text-warm-600 dark:text-warm-300",
}

const { t } = useI18n()
const cluster = useClusterStore()
const { rows, total, offset, loading, error, search, sort, sorts, unread, reading, narrowing, chosen: choice, importFile, project, projectOptions, grouped, away, showAway, resumeOn, resuming, embeddings, filtered, teamsHere, fetchSessions, page, takeoverOf, act } = useSavedSessions(() => props.tab)
const { month, creature, months, creatures, narrowed } = narrowing
const { choosing, chosen, all, deleting, isChosen, toggle: pick, toggleAll, marking, setMark, remove: deleteChosen } = choice
const { line } = useIndexReading(() => loading.value)

const deleted = useRecentlyDeletedStore()
const showDeleted = ref(false)
watch(showDeleted, () => (choosing.value = false))
onMounted(deleted.load)

const expanded = ref(new Set())
const entries = computed(() => {
  if (!grouped.value) return rows.value.map((row) => ({ key: row.key, row }))
  return groupByProject(rows.value).flatMap((head) => [{ key: `head:${head.id}`, head }, ...head.rows.map((row) => ({ key: row.key, row }))])
})

function everywhere() {
  narrowing.clear()
  project.value = ""
}

/** The config unless the label says it, the size of a team, the turns, the machines it is on. */
function factsOf(row) {
  return [
    { id: "config", text: row.config === row.label ? "" : row.config },
    { id: "members", text: row.agents > 1 ? t("sessions.agentCount", { count: row.agents }) : "" },
    { id: "turns", text: row.turns ? t("lab.history.turns", { n: row.turns }) : "" },
    { id: "machine", text: machineText(row, t) },
  ].filter((fact) => fact.text)
}

function toggle(key) {
  const next = new Set(expanded.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  expanded.value = next
}
</script>

<style scoped>
/* A row follows the list's own width, not the window's: the rail beside it takes a share on a tablet. */
.history-page,
.history-list {
  container-type: inline-size;
}
.history-row {
  grid-template-columns: 20px minmax(0, 1fr) auto;
}
.history-row > :first-child {
  align-self: start;
}
.history-head {
  flex-wrap: wrap;
}
.history-label {
  flex: 1 0 100%;
  display: -webkit-box;
  overflow: hidden;
  overflow-wrap: anywhere;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
}
.history-row > :nth-child(2),
.history-detail {
  grid-column: 2 / -1;
}
.history-when {
  grid-column: 2;
}
.history-when,
.history-actions {
  margin-top: 0.375rem;
}
.history-project {
  --el-component-size-small: 2rem;
}
@container (max-width: 27rem) {
  .history-word {
    display: none;
  }
}
@container (max-width: 20rem) {
  .history-project {
    flex: 1 1 6rem;
    width: 6rem !important;
  }
  .history-when,
  .history-actions {
    grid-column: 2 / -1;
    justify-self: start;
  }
}
@container (min-width: 46rem) {
  .history-row {
    grid-template-columns: 20px minmax(0, 1fr) 88px auto;
  }
  .history-row > :first-child {
    align-self: center;
  }
  .history-row > :nth-child(2) {
    grid-column: 2;
  }
  .history-head {
    flex-wrap: nowrap;
  }
  .history-label {
    flex: 0 1 auto;
    display: block;
    min-width: 0;
    text-overflow: ellipsis;
    unicode-bidi: plaintext;
    white-space: nowrap;
  }
  .history-when {
    grid-column: 3;
    text-align: right;
  }
  .history-when,
  .history-actions {
    margin-top: 0;
  }
}
</style>
