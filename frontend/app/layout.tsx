import type { Metadata } from "next";
import "./style.css";
export const metadata: Metadata = { title: "Madster Charge | Support", description: "EV charging support and recovery demo" };
export default function Layout({children}: Readonly<{children:React.ReactNode}>) {
  return <html lang="en"><body>{children}</body></html>;
}
