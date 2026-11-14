import type { Metadata } from "next";
import { AdminView } from "@/features/admin/admin-view";

export const metadata: Metadata = { title: "辅导员工作台" };

export default function AdminPage() {
  return <AdminView />;
}
