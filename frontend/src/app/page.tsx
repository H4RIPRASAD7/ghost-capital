"use client";
import { useEffect } from "react";
import { useRouter } from "next/navigation";
import { homeFor, readMode } from "@/lib/mode";
export default function Home() {
  const router = useRouter();
  useEffect(() => { router.replace(homeFor(readMode())); }, [router]);
  return null;
}
