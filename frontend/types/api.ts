/** Friendly names for the generated schema. Regenerate with `npm run types:generate`. */
import type { components } from "./api-schema";

type S = components["schemas"];

export type Me = S["MeOut"];
export type Membership = S["MembershipOut"];
export type Dashboard = S["DashboardOut"];
export type ManuscriptSummary = S["ManuscriptSummary"];
export type ManuscriptDetail = S["ManuscriptDetail"];
export type Version = S["VersionOut"];
export type DownloadLink = S["DownloadLink"];
export type LoginResult = S["LoginOut"];
export type Session = S["SessionOut"];
export type Device = S["DeviceOut"];
export type Consent = S["ConsentOut"];
export type Notifications = S["NotificationsOut"];
export type Member = S["MemberOut"];
export type Role = S["RoleOut"];
export type Invitation = S["InvitationOut"];
export type InvitationPreview = S["InvitationPreview"];
export type Department = S["DepartmentOut"];
export type Retention = S["RetentionOut"];
export type AuditEntry = S["AuditOut"];
export type AdminUser = S["AdminUserOut"];
export type Organisation = S["OrganisationOut"];
export type SystemStatus = S["SystemOut"];
export type Message = S["Message"];

export type Page<T> = { items: T[]; total: number; limit: number; offset: number };
export type Job = S["JobOut"];
export type Similarity = S["SimilarityOut"];
export type SimilarityMatch = S["MatchOut"];
export type Paraphrase = S["ParaphraseOut"];
export type SimilaritySource = S["SourceOut"];
export type DocumentText = S["DocumentOut"];
export type Library = S["LibraryOut"];
export type Exclusions = Required<S["ExclusionsIn"]>;
export type Report = S["ReportOut"];
export type Verification = S["VerificationOut"];
