import Link from "next/link";
import type { TitleCard } from "@/lib/types";
import { titleHref } from "@/lib/format";

export function PosterCard({
  item,
  fluid = false,
  href,
}: {
  item: TitleCard & { label?: string };
  fluid?: boolean;
  href?: string | null;
}) {
  const className = `group relative block overflow-hidden rounded-sm bg-[#222] transition duration-300 hover:z-10 hover:scale-105 ${
    fluid ? "w-full" : "w-[132px] shrink-0 md:w-[168px]"
  }`;
  const body = (
    <>
      <div className="aspect-[2/3]">
        {item.poster_url ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={item.poster_url} alt={item.title} className="h-full w-full object-cover" />
        ) : (
          <div className="flex h-full items-center justify-center px-3 text-center text-sm text-[#b3b3b3]">
            {item.title}
          </div>
        )}
      </div>
      <div
        className={`pointer-events-none absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/90 to-transparent p-2 transition ${
          item.label ? "opacity-100" : "opacity-0 group-hover:opacity-100 group-focus:opacity-100"
        }`}
      >
        <p className="line-clamp-2 text-xs font-medium">{item.title}</p>
        {item.label ? <p className="mt-1 text-[11px] text-[#d0d0d0]">{item.label}</p> : null}
      </div>
    </>
  );

  if (href === null) {
    return <div className={className}>{body}</div>;
  }
  return (
    <Link href={href || titleHref(item)} className={className}>
      {body}
    </Link>
  );
}
