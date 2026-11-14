import type { Metadata } from "next";
import { StudentView } from "@/features/student/student-view";

export const metadata: Metadata = { title: "对话" };

export default function StudentPage() {
  return <StudentView />;
}
