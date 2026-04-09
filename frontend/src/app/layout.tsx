import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Heartstamp — Visual AI Pipeline",
  description: "Upload an image for AI-powered visual analysis using CLIP",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en">
      <body className="min-h-screen">{children}</body>
    </html>
  );
}
