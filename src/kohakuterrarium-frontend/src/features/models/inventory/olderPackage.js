/** What `OlderPackage` draws for the provider `name` of `backends`; null when its package is not behind. */
export function olderPackageOf(backends, name) {
  const backend = backends.find((one) => one.name === name)
  return backend?.newer ? { ...backend, listed: Boolean(backend.model_discovery) } : null
}
