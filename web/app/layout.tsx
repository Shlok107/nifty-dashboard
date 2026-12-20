import type { Metadata, Viewport } from "next";
import "@fontsource-variable/anek-latin/standard.css";
import "@fontsource-variable/spline-sans-mono/wght.css";
import "./globals.css";

export const metadata: Metadata = {
  title: "Nifty 50 market intelligence",
  description: "Levels, options, macro and news for the Indian market. Information only, not investment advice.",
  robots: { index: false, follow: false },
};

export const viewport: Viewport = { width: "device-width", initialScale: 1 };

// Runs before the first paint, so a saved light theme never flashes dark.
const THEME = `try{var g=function(k){return JSON.parse(localStorage.getItem("nmi:v1:"+k))},d=document.documentElement;
d.dataset.theme=g("theme")||(matchMedia("(prefers-color-scheme: light)").matches?"light":"dark");
if(g("cvd"))d.dataset.cvd="on"}catch(e){}`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" data-theme="dark" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME }} />
      </head>
      <body>{children}</body>
    </html>
  );
}
