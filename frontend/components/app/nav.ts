import { Building2, FileCheck, FileText, LayoutDashboard, type LucideIcon, ScrollText, Server, Settings, Users } from "lucide-react";

export type NavItem = { href: string; label: string; icon: LucideIcon; anyOf?: string[]; platform?: string };

export const mainNav: NavItem[] = [
  { href: "/dashboard", label: "Dashboard", icon: LayoutDashboard },
  {
    href: "/manuscripts",
    label: "Manuscripts",
    icon: FileText,
    anyOf: ["manuscripts:read_own", "manuscripts:read_all", "manuscripts:read_assigned"],
  },
  {
    href: "/reports",
    label: "Reports",
    icon: FileCheck,
    anyOf: ["manuscripts:read_own", "manuscripts:read_all", "manuscripts:read_assigned"],
  },
  { href: "/organisation", label: "Organisation", icon: Building2, anyOf: ["members:read"] },
  { href: "/settings", label: "Settings", icon: Settings },
];

export const adminNav: NavItem[] = [
  { href: "/admin/users", label: "Users", icon: Users, platform: "platform:users" },
  { href: "/admin/organisations", label: "Organisations", icon: Building2, platform: "platform:organisations" },
  { href: "/admin/audit-log", label: "Audit log", icon: ScrollText, platform: "platform:audit" },
  { href: "/admin/system", label: "System", icon: Server, platform: "platform:system" },
];
