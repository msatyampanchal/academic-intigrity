"""Role and permission catalogue. `python -m app.cli sync-rbac` writes it to the database.

Deliberate choices:
* institution_admin cannot read manuscripts - only membership, policy and aggregate usage.
* super_admin holds no organisation permission at all, so platform staff cannot open manuscripts.
"""

from enum import StrEnum

from app.models.enums import RoleScope


class P(StrEnum):
    manuscripts_create = "manuscripts:create"
    manuscripts_read_own = "manuscripts:read_own"
    manuscripts_read_assigned = "manuscripts:read_assigned"
    manuscripts_read_all = "manuscripts:read_all"
    members_read = "members:read"
    members_manage = "members:manage"
    departments_manage = "departments:manage"
    analytics_read = "analytics:read"
    retention_manage = "retention:manage"
    org_audit_read = "org_audit:read"
    platform_users = "platform:users"
    platform_organisations = "platform:organisations"
    platform_audit = "platform:audit"
    platform_system = "platform:system"


DESCRIPTIONS = {
    P.manuscripts_create: "Upload manuscripts and new versions; delete your own",
    P.manuscripts_read_own: "Read manuscripts you uploaded",
    P.manuscripts_read_assigned: "Read manuscripts assigned to you for review",
    P.manuscripts_read_all: "Read every manuscript in the organisation",
    P.members_read: "See the organisation's members",
    P.members_manage: "Invite, change and remove members",
    P.departments_manage: "Create, rename and remove departments",
    P.analytics_read: "See organisation-wide aggregate usage",
    P.retention_manage: "Set how long manuscripts are kept",
    P.org_audit_read: "Read the organisation's audit log",
    P.platform_users: "Manage user accounts",
    P.platform_organisations: "Manage organisations",
    P.platform_audit: "Read the platform audit log",
    P.platform_system: "See system health",
}

SCHOLAR, REVIEWER, EDITOR = "research_scholar", "peer_reviewer", "journal_editor"
INSTITUTION_ADMIN, WORKSPACE_OWNER, SUPER_ADMIN = "institution_admin", "workspace_owner", "super_admin"

ROLES: dict[str, tuple[str, RoleScope, set[P]]] = {
    SCHOLAR: ("Research scholar", RoleScope.organisation, {P.manuscripts_create, P.manuscripts_read_own}),
    REVIEWER: ("Peer reviewer", RoleScope.organisation, {P.manuscripts_read_assigned}),
    EDITOR: (
        "Journal editor",
        RoleScope.organisation,
        {
            P.manuscripts_create,
            P.manuscripts_read_own,
            P.manuscripts_read_all,
            P.members_read,
            P.members_manage,
            P.analytics_read,
        },
    ),
    INSTITUTION_ADMIN: (
        "Institutional administrator",
        RoleScope.organisation,
        {
            P.members_read,
            P.members_manage,
            P.departments_manage,
            P.analytics_read,
            P.retention_manage,
            P.org_audit_read,
        },
    ),
    # Held only in a user's personal workspace.
    WORKSPACE_OWNER: ("Workspace owner", RoleScope.organisation, {P.retention_manage}),
    SUPER_ADMIN: (
        "Super administrator",
        RoleScope.platform,
        {P.platform_users, P.platform_organisations, P.platform_audit, P.platform_system},
    ),
}

# Which roles the holder of a role may hand out, so inviting can never be a privilege escalation.
GRANTABLE: dict[str, set[str]] = {
    INSTITUTION_ADMIN: {SCHOLAR, REVIEWER, EDITOR, INSTITUTION_ADMIN},
    EDITOR: {REVIEWER},
}
