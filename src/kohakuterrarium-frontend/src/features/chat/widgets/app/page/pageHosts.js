/**
 * The hosts that the user lets pages load from and send to, besides those their creature may use:
 * `always` for every page, `pages` for one, by its id. Kept on the server, for
 * every device of the user.
 */

import { defineStore } from "pinia"
import { ref } from "vue"

import { settingsAPI } from "@/platform/api/api"

const KEY = "kt.page.hosts"
const MAX_PAGES = 300

const hostsIn = (value) =>
  Array.isArray(value) ? value.filter((one) => typeof one === "string") : []

export const usePageHostsStore = defineStore("pageHosts", () => {
  const always = ref([])
  const pages = ref({})
  let asked = null

  function show(value) {
    always.value = hostsIn(value?.always)
    pages.value = value?.pages && typeof value.pages === "object" ? value.pages : {}
  }

  async function read() {
    show((await settingsAPI.getUIPrefs())?.values?.[KEY])
  }

  /** Settles once they are known; without an answer there are none. */
  function ready() {
    asked ??= read().catch(() => (asked = null))
    return asked
  }

  const of = (page) => [...always.value, ...hostsIn(pages.value[page])]

  /** Change what the server has now, which another device may have changed. */
  async function change(edit) {
    await read()
    const next = { always: [...always.value], pages: { ...pages.value } }
    edit(next)
    show(next)
    await settingsAPI.updateUIPrefs({ [KEY]: next })
  }

  const allowAlways = (hosts) =>
    change((next) => (next.always = [...new Set([...next.always, ...hosts])].sort()))

  const allowFor = (page, hosts) =>
    change((next) => {
      const { [page]: before, ...others } = next.pages
      const kept = Object.entries(others).slice(1 - MAX_PAGES)
      next.pages = {
        ...Object.fromEntries(kept),
        [page]: [...new Set([...hostsIn(before), ...hosts])].sort(),
      }
    })

  const forget = (host) =>
    change((next) => (next.always = next.always.filter((one) => one !== host)))

  return { always, pages, ready, read, of, allowAlways, allowFor, forget }
})
