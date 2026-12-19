import type { ContinueItem, TitleCard } from "@/lib/types";
import { ContinueCard } from "./ContinueCard";
import { PosterCard } from "./PosterCard";

export function MediaRow({
  title,
  items,
  playContinue = false,
}: {
  title: string;
  items: Array<TitleCard & { label?: string }>;
  playContinue?: boolean;
}) {
  if (!items.length) return null;
  return (
    <section className="space-y-2">
      <h2 className="px-4 text-lg font-semibold md:px-10">{title}</h2>
      <div className="row-scroll px-4 md:px-10">
        {items.map((item) =>
          playContinue ? (
            <ContinueCard key={`${item.media_type}-${item.tmdb_id}`} item={item as ContinueItem} />
          ) : (
            <PosterCard key={`${item.media_type}-${item.tmdb_id}`} item={item} />
          ),
        )}
      </div>
    </section>
  );
}
