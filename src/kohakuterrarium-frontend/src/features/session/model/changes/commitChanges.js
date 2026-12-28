/** What differs from the last commit in one folder of a session, kept as fresh as the marks of the files. */

import { computed, onBeforeUnmount, watch } from "vue"

import { folderRows } from "@/features/chat/changes/turnPaths"
import { fileKey } from "@/features/files/paths"
import { workFolders } from "@/features/files/workFolders"
import { useFileMarks } from "@/features/session/model/changes/fileMarks"
import { useChanges } from "@/features/session/touch/files/useChanges"

const NOBODY = new Map()

/**
 * `folder()` is one of `workFolders` or nothing. `state` is `{data, loading, error, repo}`,
 * `rows` are its changed files, `rowAt(path, node)` finds one in every folder that was
 * read, and `load()` asks anew.
 */
export function useCommitChanges(ctx, folder) {
  const changes = useChanges(ctx)
  const creature = computed(() => folder()?.creature || "")
  const state = computed(() => changes.at(creature.value))
  const load = () => (creature.value ? changes.load(creature.value) : null)

  const rowsOf = (one) => folderRows(one, changes.at(one.creature).data, NOBODY).other
  const rows = computed(() => (folder() ? rowsOf(folder()) : []))
  const known = computed(
    () =>
      new Map(
        workFolders(ctx.instance.value)
          .flatMap(rowsOf)
          .map((row) => [row.key, row]),
      ),
  )
  const rowAt = (path, node) => known.value.get(fileKey(node, path)) || null

  onBeforeUnmount(useFileMarks(ctx).follow(() => creature.value))
  watch(
    () => [ctx.sessionId.value, creature.value],
    () => !state.value.data && !state.value.loading && void load(),
    { immediate: true },
  )

  return { state, rows, rowAt, load }
}
