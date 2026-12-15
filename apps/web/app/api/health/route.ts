import { NextResponse } from "next/server";

import { getSystemStatus } from "@/lib/status";

export const dynamic = "force-dynamic";

// Development aid. It reveals internal service details, so gate it behind
// authentication (Phase 5) or remove it before exposing the app publicly.
export async function GET() {
  const status = await getSystemStatus();
  return NextResponse.json(status, { status: status.allUp ? 200 : 503 });
}
