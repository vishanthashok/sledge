import type { Metadata, Viewport } from "next";
import { Source_Serif_4, Inter, Alfa_Slab_One } from "next/font/google";
import "./globals.css";

const serif = Source_Serif_4({ variable: "--font-serif-face", subsets: ["latin"], display: "swap" });
const logo = Alfa_Slab_One({ variable: "--font-logo-face", weight: "400", subsets: ["latin"], display: "swap" });
const sans = Inter({ variable: "--font-sans-face", subsets: ["latin"], display: "swap" });

export const metadata: Metadata = {
  title: "SLEDGE · Travis County property tax protest",
  description: "Live comps, verified math and a ready-to-file Travis County protest in about 60 seconds.",
};

export const viewport: Viewport = { themeColor: "#14233F", width: "device-width", initialScale: 1 };

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="en">
      <body className={`${serif.variable} ${sans.variable} ${logo.variable}`}>{children}</body>
    </html>
  );
}
