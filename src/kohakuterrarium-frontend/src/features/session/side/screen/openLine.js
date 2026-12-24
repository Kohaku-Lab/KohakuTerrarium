/** Whether what is typed on this page can be read on its way to KohakuTerrarium. */

import { isLoopback } from "@/platform/hosts/address"
import { useHostsStore } from "@/platform/hosts/hosts"
import { pageOrigin } from "@/platform/hosts/pageOrigin"

export function isOpenLine() {
  const { protocol, hostname } = new URL(useHostsStore().loginHost?.url || pageOrigin())
  return protocol === "http:" && !isLoopback(hostname)
}
