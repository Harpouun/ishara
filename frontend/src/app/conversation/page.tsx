import type { Metadata } from "next";
import { ConversationScreen } from "@/components/conversation/conversation-screen";

export const metadata: Metadata = { title: "Ishara · محادثة" };

export default function ConversationPage() {
  return <ConversationScreen />;
}
