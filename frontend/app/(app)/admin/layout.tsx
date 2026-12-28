"use client";

import { usePathname } from "next/navigation";
import { adminNav } from "@/components/app/nav";
import { EmptyState } from "@/components/ui/surface";
import { useSession } from "@/hooks/use-session";

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const { canPlatform } = useSession();
  const item = adminNav.find((i) => pathname.startsWith(i.href));
  // The API enforces this too; here it only avoids showing a page that cannot load.
  if (!item?.platform || !canPlatform(item.platform)) {
    return <EmptyState title="Page not available">Your account does not include platform administration.</EmptyState>;
  }
  return children;
}
