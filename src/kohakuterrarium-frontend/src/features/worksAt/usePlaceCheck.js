/** Tries a place and makes what is missing there. */

import { ref } from "vue"

import { filesAPI } from "@/platform/api/api"
import { placeNode } from "@/platform/api/placeNode"
import { refusalText } from "@/features/worksAt/reasons"
import { placesAPI } from "@/state/places/placesApi"

export function usePlaceCheck({ node, t }) {
  const told = ref(null)
  const error = ref("")
  const busy = ref(false)
  /** The text that `told` is about. */
  const tried = ref("")

  async function during(work) {
    busy.value = true
    error.value = ""
    try {
      return await work()
    } catch (err) {
      told.value = null
      error.value = refusalText(err, t)
      return null
    } finally {
      busy.value = false
    }
  }

  /** Whether the place answers and has its folder. */
  async function check(text) {
    tried.value = text
    told.value = await during(() => placesAPI.check(text, node()))
    return !!told.value?.ok && told.value.about.folder?.exists !== false
  }

  async function know(key) {
    told.value = await during(() => placesAPI.knowHost(tried.value, key, node()))
  }

  async function makeFolder(path) {
    const { base } = told.value.place
    await during(() => filesAPI.at(placeNode(node(), base)).makeFolder(path))
    if (!error.value) await check(tried.value)
  }

  function forget() {
    told.value = null
    error.value = ""
  }

  return { told, error, busy, check, know, makeFolder, forget }
}
