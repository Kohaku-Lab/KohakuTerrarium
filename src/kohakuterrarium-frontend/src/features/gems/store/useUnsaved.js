/** What the user changed in the settings of a Gems and has not saved, while this page is open. */

import { computed } from "vue"

import { changesOf, draftOf, withChanges } from "@/features/gems/model/draft"
import { useHostsStore } from "@/platform/hosts/hosts"
import { useGemsStore } from "@/state/gems/gems"

/** `gem()` is the Gems of that `id` as the server has it now, or null. */
export function useUnsaved(id, gem) {
  const gems = useGemsStore()
  const key = `${useHostsStore().activeHostId ?? ""}:${id}`
  const saved = () => draftOf(gem())

  /** The settings as the user left them: what is saved, with the fields they changed. */
  const draft = () => withChanges(saved(), gems.unsaved[key])
  const isUnsaved = computed(
    () => !!gem()?.settings && !!gems.unsaved[key] && !!changesOf(draft(), saved()),
  )

  /** Keep what differs in `now` from `before`, which is what is saved. */
  function keep(now, before = saved()) {
    const changes = changesOf(now, before)
    if (changes) gems.unsaved[key] = changes
    else delete gems.unsaved[key]
  }
  /** `sent` was saved: only what was changed after that waits. */
  const settle = (sent) => keep(withChanges(sent, gems.unsaved[key]), sent)

  /** There is nothing any more that it could be saved to. */
  const forget = () => delete gems.unsaved[key]

  return { draft, isUnsaved, keep, settle, forget }
}
