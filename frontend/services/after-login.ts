const KEY = "after-login";

/** Kept in sessionStorage, not the URL: the destination may carry an invitation token. */
export const rememberDestination = (path: string) => sessionStorage.setItem(KEY, path);

export function takeDestination(): string {
  const path = sessionStorage.getItem(KEY);
  sessionStorage.removeItem(KEY);
  return path && /^\/(?![/\\])/.test(path) ? path : "/dashboard";
}
