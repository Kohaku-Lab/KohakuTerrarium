/** The places where creatures work at a screen, on one node, and setting one up. */

import { computed, ref } from "vue"

import { computerAPI } from "@/features/settings/computer/computerApi"
import { usePolled } from "@/features/settings/computer/usePolled"
import { apiErrorDetail } from "@/platform/api/apiErrors"

/** A place of another system than this machine's can never be used here. */
const FOREIGN = new Set(["not_linux", "not_windows", "not_macos"])

/** `node()` names the node; `opens(place)` is awaited before a place is set up for the first time. */
export function usePlaces(node, opens = () => {}) {
  const polled = usePolled(
    () => computerAPI.read(node()),
    (now) =>
      now.known.some(
        (place) =>
          place.status === "setting_up" || (place.chosen && place.reason === "permissions_missing"),
      ),
  )
  const { value: settings, error, busy, run } = polled
  /** The place whose licences the user is reading, and these. */
  const asking = ref(null)
  const places = computed(() =>
    (settings.value?.known || []).filter((place) => !FOREIGN.has(place.reason) || place.chosen),
  )

  /** Set a place up, after the user has read the licences it still needs. */
  async function setUp(place) {
    const from = node()
    busy.value = true
    let licences
    try {
      licences = place.licensed ? await computerAPI.licences(from, place.id) : []
    } catch (err) {
      error.value = apiErrorDetail(err)
      return
    } finally {
      busy.value = false
    }
    if (from !== node()) return
    if (licences.length) asking.value = { place, licences }
    else await begin(place, [])
  }

  async function acceptLicences() {
    const { place, licences } = asking.value
    asking.value = null
    await begin(
      place,
      licences.map((licence) => licence.fingerprint),
    )
  }

  async function begin(place, accepted) {
    error.value = ""
    if (place.status !== "ready") await opens(place)
    if (!error.value) await run(() => computerAPI.setUp(node(), place.id, accepted))
  }

  return { ...polled, settings, places, asking, setUp, acceptLicences }
}
