import type { Metadata } from "next";

import { LandingPage } from "@/components/marketing/landing-page";

export const metadata: Metadata = {
  title: "Foresight — Know what's coming",
  description:
    "An AI financial intelligence workspace for small businesses. Forecast 30, 60, and 90 days from the records you already keep.",
};

export default function HomePage() {
  return <LandingPage />;
}
