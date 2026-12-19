"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import { useEffect, useState } from "react";
import { PosterCard } from "@/components/PosterCard";
import { api } from "@/lib/api";
import type { PersonDetails } from "@/lib/types";

export default function PersonPage() {
  const params = useParams<{ id: string }>();
  const [person, setPerson] = useState<PersonDetails | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setPerson(null);
    setError(null);
    api
      .person(params.id)
      .then(setPerson)
      .catch(() => setError("לא הצלחנו לטעון את השחקן."));
  }, [params.id]);

  if (error) {
    return <p className="px-6 py-28 text-center text-[#f0c9c9]">{error}</p>;
  }
  if (!person) {
    return <p className="px-6 py-28 text-center text-[#b3b3b3]">טוען...</p>;
  }

  return (
    <div className="px-4 pb-16 pt-28 md:px-10">
      <Link href="/" className="text-sm text-[#b3b3b3] hover:text-white">
        חזרה
      </Link>
      <div className="mt-6 flex flex-col gap-6 md:flex-row md:items-start">
        <div className="h-40 w-40 overflow-hidden rounded-full bg-[#222]">
          {person.profile_url ? (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={person.profile_url} alt={person.name} className="h-full w-full object-cover" />
          ) : null}
        </div>
        <div className="max-w-3xl">
          <h1 className="text-4xl font-black">{person.name}</h1>
          {person.biography ? <p className="mt-4 text-sm leading-7 text-[#d0d0d0]">{person.biography}</p> : null}
        </div>
      </div>
      <section className="mt-10 space-y-4">
        <h2 className="text-lg font-semibold">שיחק/ה גם ב</h2>
        <div className="row-scroll">
          {person.credits.map((item) => (
            <PosterCard key={`${item.media_type}-${item.tmdb_id}`} item={item} />
          ))}
        </div>
      </section>
    </div>
  );
}
