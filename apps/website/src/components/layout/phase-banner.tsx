import Link from "next/link";

/**
 * Phase banner: a small tag plus one line of status text, separated from
 * the header by a 1px rule. The tag describes the data, not a service phase.
 */
export function PhaseBanner() {
  return (
    <div className="container-page border-b border-[#cecece] py-[8px] sm:py-[10px]">
      {/* Inline flow, not a side-by-side table cell: on narrow screens the
          text wraps full-width under the tag instead of squeezing into a
          tall column beside it. */}
      <p className="m-0 text-base leading-[20px] text-foreground">
        <span className="mr-[10px] inline-block whitespace-nowrap bg-[#1d70b8] px-2 pb-[3px] pt-[2px] align-middle font-sans text-base font-bold uppercase leading-[20px] text-white sm:mr-[15px]">
          Open data
        </span>
        An independent registry for Philippine facilities. Check each record&apos;s{" "}
        <Link href="/methodology">source and publication status</Link> before reusing it.
      </p>
    </div>
  );
}
