import { Suspense } from "react";
import { GridSkeleton } from "@/components/Skeletons";
import { SearchClient } from "./SearchClient";

export default function SearchPage() {
  return (
    <Suspense
      fallback={
        <div className="mx-auto max-w-7xl px-4 py-10 md:px-8">
          <GridSkeleton />
        </div>
      }
    >
      <SearchClient />
    </Suspense>
  );
}
