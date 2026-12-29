import type { Role } from "../api";

// Everyone lands on the dashboard; it shows the applicant or the staff version by role.
export const homeFor = (_role: Role): string => "/dashboard";

export const isStaff = (role: Role | undefined): boolean => role === "ADMIN" || role === "UNDERWRITER";

export const ROLE_LABEL: Record<Role, string> = { APPLICANT: "Applicant", UNDERWRITER: "Underwriter", ADMIN: "Admin" };
