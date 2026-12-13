import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "ProofTrail — Source-grounded legal research",
  description: "A local workspace for reviewing legal claims against uploaded source documents.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>{children}</body>
    </html>
  );
}
