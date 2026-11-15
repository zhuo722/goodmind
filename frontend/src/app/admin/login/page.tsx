import type { Metadata } from "next";
import { StaffLoginView } from "@/features/auth/staff-login-view";

export const metadata: Metadata = {
  title: "Care Team sign-in",
  robots: { index: false, follow: false },
};

export default function StaffLoginPage() {
  return <StaffLoginView />;
}
