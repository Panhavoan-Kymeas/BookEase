/**
 * The access token lives only in memory (never localStorage), so XSS cannot read a persisted
 * credential. The long-lived refresh token is an HttpOnly cookie the JS cannot see at all.
 */
let accessToken: string | null = null;
let sessionExpiredListener: (() => void) | null = null;

export const tokenStore = {
  get: () => accessToken,
  set: (token: string | null) => {
    accessToken = token;
  },
  onSessionExpired: (listener: (() => void) | null) => {
    sessionExpiredListener = listener;
  },
  notifySessionExpired: () => sessionExpiredListener?.(),
};
