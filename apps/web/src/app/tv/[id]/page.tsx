"use client";

import { useParams } from "next/navigation";
import { TitleView } from "@/components/TitleView";

export default function TvPage() {
  const params = useParams<{ id: string }>();
  return <TitleView mediaType="tv" id={params.id} />;
}
