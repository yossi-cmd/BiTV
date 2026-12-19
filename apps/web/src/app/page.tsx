"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { MediaRow } from "@/components/MediaRow";
import { HomeSkeleton } from "@/components/Skeletons";
import { api } from "@/lib/api";
import { titleHref } from "@/lib/format";
import type { ContinueItem, HomeResponse } from "@/lib/types";

export default function HomePage() {
  const [data, setData] = useState<HomeResponse | null>(null);
  const [continueItems, setContinueItems] = useState<ContinueItem[]>([]);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api
      .home()
      .then(setData)
      .catch(() => setError("לא הצלחנו לטעון את דף הבית."));
    api
      .continueWatching()
      .then((payload) => setContinueItems(payload.items || []))
      .catch(() => setContinueItems([]));
  }, []);

  if (error) {
    return <p className="px-6 py-28 text-center text-[#f0c9c9]">{error}</p>;
  }
  if (!data) {
    return <HomeSkeleton />;
  }

  const hero = data.hero;

  return (
    <div className="pb-16">
      {hero ? (
        <section className="relative min-h-[78vh] overflow-hidden">
          {hero.backdrop_url ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={hero.backdrop_url} alt="" className="absolute inset-0 h-full w-full object-cover" />
          ) : (
            <div className="absolute inset-0 bg-[#181818]" />
          )}
          <div className="absolute inset-0 bg-gradient-to-l from-[#141414] via-[#141414]/55 to-transparent" />
          <div className="absolute inset-0 bg-gradient-to-t from-[#141414] via-transparent to-black/30" />
          <div className="relative flex min-h-[78vh] flex-col justify-end px-4 pb-28 md:px-10">
            <h1 className="max-w-3xl text-4xl font-black md:text-6xl">{hero.title}</h1>
            <p className="mt-4 max-w-xl text-base leading-7 text-[#e5e5e5] line-clamp-2">
              {hero.overview || ""}
            </p>
            <div className="mt-6">
              <Link
                href={titleHref(hero)}
                className="btn-primary inline-flex rounded-sm px-7 py-2.5 font-semibold"
              >
                צפה
              </Link>
            </div>
          </div>
        </section>
      ) : null}

      <div className={`space-y-8 ${hero ? "-mt-16 relative z-10" : "pt-24"}`}>
        {continueItems.length ? <MediaRow title="המשך צפייה" items={continueItems} playContinue /> : null}
        {data.rows.map((row) => (
          <MediaRow key={row.id} title={row.title} items={row.items} />
        ))}
      </div>
    </div>
  );
}
