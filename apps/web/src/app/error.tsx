"use client";

export default function Error({
  retry,
}: {
  error: Error & { digest?: string };
  retry: () => void;
}) {
  return (
    <div className="px-6 py-28 text-center">
      <h1 className="text-2xl font-bold">משהו השתבש</h1>
      <button
        type="button"
        onClick={() => retry()}
        className="btn-primary mt-6 rounded-sm px-5 py-2 font-semibold"
      >
        נסה שוב
      </button>
    </div>
  );
}
