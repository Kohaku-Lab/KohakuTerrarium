import { translate } from "@/platform/i18n/i18n"
import { detailText } from "@/platform/api/apiErrors"
import { readSaid } from "@/platform/api/said"

const NO_ANSWER = {
  ERR_NETWORK: "request.noAnswer",
  ECONNABORTED: "request.late",
  ETIMEDOUT: "request.late",
}

function reason(error) {
  const said = detailText(error.response?.data?.detail)
  if (said) return said
  const key = error.response ? "request.status" : NO_ANSWER[error.code]
  if (!key) return error.message
  return translate(document.documentElement.lang || "en", key, {
    status: error.response?.status,
  })
}

/** Makes the `message` of every failed request of `client` the server's reason, or a sentence in the page's language. */
export function sayWhyRequestsFail(client) {
  client.interceptors.response.use(undefined, (error) => {
    readSaid(error)
    error.message = reason(error)
    return Promise.reject(error)
  })
}
