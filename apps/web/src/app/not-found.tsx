import Link from "next/link";

export default function NotFound() {
  return (
    <div className="px-6 py-28 text-center">
      <h1 className="text-2xl font-bold">העמוד לא נמצא</h1>
      <Link href="/" className="mt-6 inline-block text-white underline">
        חזרה לבית
      </Link>
    </div>
  );
}
