/** What a KohakuTerrarium leaves open (`/api/audit`), and closing one thing of it. */

import api from "@/platform/api/api"

export const auditAPI = {
  /** `{ findings, silent, coming }`; a finding's `node` is empty for the host itself. */
  async read() {
    return (await api.get("/audit")).data
  },
  /** New sessions of `node` ask before creatures change something. */
  async ask(node) {
    return (await api.post("/audit/ask", { node })).data
  },
  /** The session of `creature` asks about `tool` again. */
  async forget({ node, creature, tool }) {
    return (await api.post("/audit/forget", { node, creature, tool })).data
  },
  /** New accounts need an invitation. */
  async inviteOnly() {
    return (await api.put("/auth/admin/registration", { mode: "invite_only" })).data
  },
}
