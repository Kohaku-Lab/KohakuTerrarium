/** Client for `/api/places`, and for the place of a creature that runs. */

import api from "@/platform/api/api"

const enc = encodeURIComponent
const get = async (url, params) => (await api.get(url, { params })).data
const post = async (url, body, more) => (await api.post(url, body, more)).data
const creature = (session, id) => `/sessions/${enc(session)}/creatures/${enc(id)}/place`
/** A place that must be reached first takes longer than other answers. */
const PATIENT = { timeout: 90_000 }

export const placesAPI = {
  list: () => get("/places"),
  /** The names of the creatures that work at a saved place now. */
  whoWorksAt: async (name) => (await get("/places/at", { name })).creatures,
  save: (place, was = "") => post("/places", place, { params: was ? { was } : {} }),
  remove: async (name, { clean = false } = {}) =>
    (await api.delete(`/places/${enc(name)}`, { params: { clean }, ...PATIENT })).data,
  /** `{ok, about, ms}` or `{ok: false, reason}`. */
  check: (text, node = "_host") => post("/places/check", { text, node }, PATIENT),
  knowHost: (text, key, node = "_host") => post("/places/know-host", { text, key, node }, PATIENT),
  containers: (node = "_host") => get("/places/containers", { node }),
  newContainer: (image, node = "_host") => post("/places/containers", { image, node }),
  job: (id, seen) => get(`/jobs/${enc(id)}`, { seen, wait: 10 }),
  packageTools: (configPath, node = "_host") =>
    get("/places/package-tools", { config_path: configPath, node }),
  /** The lines to paste, one for each address of this KT. */
  newCall: (address = "") => post("/places/calls", { address }),
  call: (code) => get(`/places/calls/${enc(code)}`),
  letGo: async (name) => (await api.delete(`/places/callers/${enc(name)}`)).data,

  /** Let a creature work elsewhere, or here in `folder` with an empty `worksAt`. */
  workAt: async (session, id, { worksAt, folder = "", packageTools = null }) =>
    (
      await api.put(
        creature(session, id),
        { works_at: worksAt, folder, package_tools_here: packageTools },
        PATIENT,
      )
    ).data,
  letPackageTools: async (session, id, allowed) =>
    (await api.put(creature(session, id), { package_tools_here: allowed })).data,
  again: (session, id) => post(`${creature(session, id)}/again`, undefined, PATIENT),
}
