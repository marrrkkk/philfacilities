import { Skeleton } from "@/components/ui/skeleton";

export default function Loading() {
  return (
    <div
      className="container-page py-10"
      role="status"
      aria-busy="true"
      aria-label="Loading page"
    >
      <Skeleton className="h-4 w-48" />
      <Skeleton className="mt-8 h-12 w-2/3" />
      <Skeleton className="mt-3 h-5 w-1/2" />
      <div className="mt-8 grid gap-4 sm:grid-cols-3">
        {[0, 1, 2].map((index) => (
          <Skeleton key={index} className="h-28 w-full" />
        ))}
      </div>
      <p className="mt-6 font-ui text-sm font-semibold text-[#0038a8]">Loading datasets…</p>
      <div className="mt-4 space-y-3">
        {[0, 1, 2, 3].map((index) => (
          <Skeleton key={index} className="h-20 w-full" />
        ))}
      </div>
    </div>
  );
}
