import { getStatistics } from "@/lib/api";

import { DirectoryStatsStrip } from "./directory-stats-strip";

/**
 * Streamed coverage figures. The directory shell, filters and result list no
 * longer wait for the national statistics scan; this server component fills
 * the strip when the aggregate is ready.
 */
export async function DirectoryCoverage({
  publishedFallback,
  datasets,
  agencies,
}: {
  publishedFallback: number | null;
  datasets: number | null;
  agencies: number | null;
}) {
  const statistics = await getStatistics().catch(() => null);
  return (
    <DirectoryStatsStrip
      stats={{
        published: statistics?.published_facilities ?? publishedFallback,
        geocoded: statistics?.with_coordinates ?? null,
        datasets,
        agencies,
        asOf: statistics?.as_of ?? null,
      }}
    />
  );
}
