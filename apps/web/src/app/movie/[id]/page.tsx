"use client";

import { useParams } from "next/navigation";
import { TitleView } from "@/components/TitleView";

export default function MoviePage() {
  const params = useParams<{ id: string }>();
  return <TitleView mediaType="movie" id={params.id} />;
}
