// What a member's role may do in the dashboard. It only hides controls: the API checks every
// request itself and its 403 is the real answer (FR-AUTH-04, FR-SEC-03).
export type Membership = { tenant_id: string; tenant_name: string; role: string };

/** The role in the selected tenant; "" (which may do nothing) when it is not known. */
export function roleIn(memberships: Membership[], tenantId: string | undefined): string {
  return memberships.find((m) => m.tenant_id === tenantId)?.role ?? "";
}

/** Viewers only read. */
export function canWrite(role: string | undefined): boolean {
  return role === "owner" || role === "admin" || role === "developer";
}

/** Owners and admins read usage (FR-BIL-03). */
export function isManager(role: string | undefined): boolean {
  return role === "owner" || role === "admin";
}
