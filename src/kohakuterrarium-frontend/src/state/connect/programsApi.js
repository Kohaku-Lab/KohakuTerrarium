/** Claude Code, Codex and Antigravity as creatures that KT starts: their state, and what one needs. */

import api, { detached } from "@/platform/api/api"

const on = (node) => (node && node !== "_host" ? { node } : {})

export const programsAPI = {
  /**
   * The programs on machine `node`: `[{id, name, detail, about, usable, asks_sign_in, installs,
   * package, page, command, terms, button}]`.
   */
  async list(lang, node) {
    return (await api.get("/programs", { params: { lang, ...on(node) } })).data
  },
  /**
   * Installs and checks what a creature of `program` needs: `{creature, models: [{id, name}],
   * model}`, or `{problem}` as setup shows it.
   */
  async prepare(program, lang, node) {
    const url = `/programs/${encodeURIComponent(program)}/prepare`
    return (await detached.post(url, undefined, { params: { lang, ...on(node) } })).data
  },
}
