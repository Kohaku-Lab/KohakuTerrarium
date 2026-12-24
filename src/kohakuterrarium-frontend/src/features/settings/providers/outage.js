/** The providers of `backends` whose creatures can wait for a service that is away: an older server does not say `outage`, an agent of another program waits by itself. */
export const withOutage = (backends) =>
  backends.filter((one) => one.outage && one.available && !one.exclusive_to)

export const hasOutage = (backends) => withOutage(backends).length > 0
