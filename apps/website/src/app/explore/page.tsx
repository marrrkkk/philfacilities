import { redirect } from "next/navigation";

import { firstSearchParam } from "@/lib/api/query";

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

/**
 * The atlas moved into `/map`, where 3D, 2D, and satellite are modes of the
 * same experience. Keep old links working by forwarding the drill state.
 */
export default async function ExplorePage({ searchParams }: { searchParams: SearchParams }) {
  const raw = await searchParams;
  const params = new URLSearchParams();
  for (const key of ["r", "p", "m", "b", "view"] as const) {
    const value = firstSearchParam(raw[key]);
    if (value) params.set(key, value);
  }
  if (!params.has("view")) params.set("view", "2d");
  const search = params.toString();
  redirect(`/map${search ? `?${search}` : ""}`);
}
