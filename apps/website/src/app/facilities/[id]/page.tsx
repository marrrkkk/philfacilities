import { permanentRedirect } from "next/navigation";

/**
 * Legacy detail route: profiles used to render at /facilities/facilities/<slug>
 * because this segment sat under the /facilities basePath. They now live at
 * app/[id]; keep old shared links working with a permanent redirect.
 * (next.config redirects() are not honored by the vinext/Cloudflare build.)
 */
export default async function LegacyFacilityPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  permanentRedirect(`/${id}`);
}
