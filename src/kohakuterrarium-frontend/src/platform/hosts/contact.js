import { useAuthStore } from "@/platform/hosts/auth"

/** `text`, which sends the reader to an administrator, with whom to ask where that is known. */
export function withContact(text, contact = useAuthStore().contact) {
  return contact ? `${text} ${contact}` : text
}
