"use client";

type AtlasUnavailableProps = { message: string };

export function AtlasUnavailable({ message }: AtlasUnavailableProps) {
  return (
<div className="flex min-h-[calc(100dvh-var(--header-height))] items-center justify-center border-t border-border bg-atlas-bg p-6">
        <div className="max-w-md border border-border bg-white p-6 shadow-sun">
          <p className="eyebrow text-primary">Atlas unavailable</p>
          <h1 className="mt-2 font-display text-2xl font-extrabold">The map index could not load</h1>
          <p className="mt-2 font-sans text-sm text-muted-foreground">{message}</p>
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="mt-4 h-10 border border-primary bg-primary px-4 font-ui text-sm font-bold text-white"
          >
            Retry
          </button>
        </div>
      </div>  );
}

type AtlasStatusNoticesProps = {
  geoError: string | null;
  geoLoading: boolean;
  mapError: string | null;
  onRetryBoundaries: () => void;
};

export function AtlasStatusNotices({
  geoError,
  geoLoading,
  mapError,
  onRetryBoundaries,
}: AtlasStatusNoticesProps) {
  return (
    <>
      {geoError && !geoLoading && (
        <div className="absolute left-1/2 top-20 z-40 w-[min(28rem,calc(100%-2rem))] -translate-x-1/2 border border-warning bg-warning-bg p-3 font-ui text-sm text-warning-ink shadow-warning">
          <p>{geoError} Facility records are still listed in the panel.</p>
          <button
            type="button"
            onClick={() => onRetryBoundaries()}
            className="mt-2 border border-warning bg-white px-2 py-1 font-ui text-xs font-bold text-warning-ink"
          >
            Retry boundaries
          </button>
        </div>
      )}

      {mapError && (
        <div className="absolute bottom-4 left-1/2 z-40 -translate-x-1/2 border border-destructive bg-danger-bg px-3 py-2 font-ui text-xs text-danger-ink shadow-danger">
          {mapError}
        </div>
      )}

    </>
  );
}
