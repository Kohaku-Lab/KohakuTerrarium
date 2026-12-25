/**
 * The programs that KT installs itself, in its app on a phone. Every call answers how far the
 * program is: `{kept: {version, newer, size, stage, done, total, begun, fault, expects},
 * sign_in: {state, url, fault} | null}`.
 */

import api from "@/platform/api/api"

const at = (program, what) => `/programs/${encodeURIComponent(program)}/${what}`

export const keptAPI = {
  look: async (program) => (await api.get(at(program, "kept"))).data,
  /** Install it, or its newest version, or go on with what was broken off. */
  install: async (program) => (await api.post(at(program, "kept"))).data,
  stop: async (program) => (await api.post(at(program, "kept/stop"))).data,
  remove: async (program) => (await api.delete(at(program, "kept"))).data,
  /** Let the program ask for a login; `code` hands it what its page showed. */
  signIn: async (program) => (await api.post(at(program, "sign-in"))).data,
  code: async (program, code) => (await api.post(at(program, "sign-in/code"), { code })).data,
  endSignIn: async (program) => (await api.delete(at(program, "sign-in"))).data,
}
