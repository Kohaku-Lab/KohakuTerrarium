/**
 * The programs that KT installs itself, in its app on a phone. Every call answers how far the
 * program is: `{kept: {version, newer, size, stage, done, total, begun, fault, expects},
 * signing_in}`. Its login goes over `/ws/programs/{program}/sign-in`.
 */

import api from "@/platform/api/api"

const at = (program, what) => `/programs/${encodeURIComponent(program)}/${what}`

export const keptAPI = {
  look: async (program) => (await api.get(at(program, "kept"))).data,
  /** Install it, or its newest version, or go on with what was broken off. */
  install: async (program) => (await api.post(at(program, "kept"))).data,
  stop: async (program) => (await api.post(at(program, "kept/stop"))).data,
  remove: async (program) => (await api.delete(at(program, "kept"))).data,
  /** End the program that waits for a login. */
  endSignIn: async (program) => (await api.delete(at(program, "sign-in"))).data,
}
