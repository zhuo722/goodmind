import type { Metadata } from "next";
import { AdminView } from "@/features/admin/admin-view";

export const metadata: Metadata = {
  title: "Care Team workspace",
  robots: { index: false, follow: false },
};

export default function AdminPage() {
  return <AdminView />;
}
