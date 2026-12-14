const noop = () => {}

// The shared chat store consults the Dashboard's conversations store for
// workspace-move state, but this live-only view owns no project list and
// originates no moves: the server's pwd_change_pending rejection (and its
// warning) still surfaces; the refresh the Dashboard would run has no list
// to refill here, so it is a resolved no-op.
export const useConversationsStore = () => ({
  isPwdChangePending: () => false,
  fetchAll: async () => {},
})

export const useClusterStore = () => ({ isCluster: false, markSiteOffline: noop })
export const useInstancesStore = () => ({ current: null })
export const useMessagesStore = () => ({ addChannelMessage: noop })
export const useNotificationsStore = () => ({ push: noop })
export const useStatusStore = () => ({ reset: noop, handleActivity: noop })
