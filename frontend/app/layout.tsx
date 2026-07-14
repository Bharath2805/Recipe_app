import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "NutriWell Kitchen",
  description: "AI-assisted recipe generation with visible nutrition provenance"
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body>
        <noscript className="noscript">
          NutriWell Kitchen needs JavaScript for recipe generation, validation, and saved recipe review.
        </noscript>
        {children}
      </body>
    </html>
  );
}
