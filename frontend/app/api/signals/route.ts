import { NextResponse } from "next/server";

const BACKEND = process.env.NEXT_PUBLIC_BACKEND_URL || "http://localhost:8000";

export async function GET() {
  const res  = await fetch(`${BACKEND}/signals`, { next: { revalidate: 0 } });
  const data = await res.json();
  return NextResponse.json(data);
}
