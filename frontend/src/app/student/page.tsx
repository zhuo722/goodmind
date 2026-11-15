import type { Metadata } from "next";
import { StudentView } from "@/features/student/student-view";

export const metadata: Metadata = { title: "Conversation" };

export default function StudentPage() {
  return <StudentView />;
}
