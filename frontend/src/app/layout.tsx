import type { ReactNode } from "react";
import "./globals.css";

export const metadata = {
  title: "ORCA",
  description: "Marine Ecosystem Reasoning with Collaborative Agents",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en">
      <body className="h-screen">{children}</body>
    </html>
  );
}
