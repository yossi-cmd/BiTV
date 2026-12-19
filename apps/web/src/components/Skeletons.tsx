export function HomeSkeleton() {
  return (
    <div className="space-y-8 pb-16">
      <div className="skeleton h-[78vh] w-full" />
      {[0, 1, 2].map((row) => (
        <div key={row} className="space-y-3 px-4 md:px-10">
          <div className="skeleton h-6 w-40 rounded" />
          <div className="flex gap-2 overflow-hidden">
            {Array.from({ length: 8 }).map((_, index) => (
              <div key={index} className="skeleton h-56 w-36 shrink-0 rounded-sm" />
            ))}
          </div>
        </div>
      ))}
    </div>
  );
}

export function GridSkeleton() {
  return (
    <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 md:grid-cols-5 lg:grid-cols-6">
      {Array.from({ length: 12 }).map((_, index) => (
        <div key={index} className="skeleton aspect-[2/3] rounded-sm" />
      ))}
    </div>
  );
}

export function TitleSkeleton() {
  return <div className="skeleton h-[72vh] w-full" />;
}
