import { Skeleton } from "@/components/ui/skeleton";

/** Route-level loading state shaped like the directory's two-state layout. */
export default function Loading() {
  return (
    <div
      className="container-page py-10"
      role="status"
      aria-busy="true"
      aria-label="Loading page"
    >
      <Skeleton className="h-4 w-40" />
      <Skeleton className="mt-8 h-12 w-2/3" />
      <Skeleton className="mt-3 h-5 w-1/2" />
      <div className="mt-8 grid grid-cols-2 gap-4 border-y border-[#d1d8e6] py-5 sm:grid-cols-4">
        {[0, 1, 2, 3].map((index) => (
          <div key={index}>
            <Skeleton className="h-8 w-24" />
            <Skeleton className="mt-2 h-3 w-20" />
          </div>
        ))}
      </div>
      <div className="mt-6 border border-[#d1d8e6] bg-[#f4f7fc] p-4">
        <Skeleton className="h-10 w-full" />
        <div className="mt-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {[0, 1, 2].map((index) => (
            <Skeleton key={index} className="h-10 w-full" />
          ))}
          <Skeleton className="h-10 w-full" />
        </div>
      </div>
      <p className="mt-6 font-ui text-sm font-semibold text-[#0038a8]">Loading facilities…</p>
      <div className="mt-4 space-y-3">
        {[0, 1, 2].map((index) => (
          <Skeleton key={index} className="h-24 w-full" />
        ))}
      </div>
    </div>
  );
}
