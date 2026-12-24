import api from "@/platform/api/api"

export const appSecretsAPI = {
  /**
   * `{ mode, active, available, backend, locked_by }` for this machine's API-key store;
   * `locked_by` names the environment variable that decides it, or is empty.
   */
  async status() {
    const { data } = await api.get("/app/secret-store")
    return data
  },

  /** Move every stored API key to ``"file"`` or ``"keychain"``; resolves the new status. */
  async setMode(mode) {
    const { data } = await api.post("/app/secret-store", { mode })
    return data
  },
}
