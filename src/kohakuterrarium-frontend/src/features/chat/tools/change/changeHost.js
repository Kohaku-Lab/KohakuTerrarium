/**
 * What a session gives the cards of changed files: `{able(), follow(), isUndone(change, n),
 * run(items, {again})}` for the conversation they stand in, with items `{change, call,
 * only}`. `able` says whether anything can be taken back now, `follow` learns what is taken back already and `run` answers `{done, refused}`.
 * `shortPath(path)` is a path as seen from where the creature works.
 * Without a host a card shows its change and nothing more.
 */

import { inject, provide } from "vue"

const CHANGE_HOST_KEY = Symbol("kt-changes")

export function provideChangeHost(host) {
  provide(CHANGE_HOST_KEY, host)
}

export function useChangeHost() {
  return inject(CHANGE_HOST_KEY, null)
}
