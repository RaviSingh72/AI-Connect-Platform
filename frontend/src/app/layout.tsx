import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "AI Connect — Smart AI Voice & WhatsApp Platform",
  description:
    "Unified Personal and Business AI Communication Platform for AI Voice Calling and Official WhatsApp Cloud API.",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
