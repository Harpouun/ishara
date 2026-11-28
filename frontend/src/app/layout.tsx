import type { Metadata, Viewport } from "next";
import { Readex_Pro } from "next/font/google";
import { ServiceWorker } from "@/components/service-worker";
import { AppStateProvider } from "@/lib/state/app-state";
import "./globals.css";

// One family for Arabic and Latin, built for legibility at counter distance. Self-hosted at build time.
const readex = Readex_Pro({
  subsets: ["arabic", "latin"],
  variable: "--font-readex",
  display: "swap",
});

export const metadata: Metadata = {
  title: "Ishara · إشارة",
  description: "Interpreter between Moroccan Sign Language and Darija, Arabic and French at service counters.",
  applicationName: "Ishara",
  manifest: "/manifest.webmanifest",
  icons: { icon: "/icon.svg", apple: "/icon-192.png" },
  robots: { index: false, follow: false },
  referrer: "no-referrer",
  // The app translates on purpose; browser auto-translation would rewrite signs and messages (and mangles Darija).
  other: { google: "notranslate" },
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#15130f",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // Darija is the default screen language; the app state updates lang and dir when it changes.
    <html lang="ar-MA" dir="rtl" translate="no" className={`notranslate ${readex.variable}`}>
      <body>
        <AppStateProvider>
          <div className="app-shell">{children}</div>
        </AppStateProvider>
        <ServiceWorker />
      </body>
    </html>
  );
}
