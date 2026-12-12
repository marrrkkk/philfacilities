import Link from "next/link";

import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export default function NotFound() {
  return (
    <div className="container-page py-[30px]">
      <div className="max-w-2xl">
        <p className="eyebrow mb-[5px]">404</p>
        <h1 className="mb-[30px]">Page not found</h1>
        <p className="mb-[15px] font-sans text-[19px] leading-[25px]">
          The facility, dataset, or page may not be published, may have moved, or may never have
          existed. A missing record is not evidence that the real-world facility does not exist.
        </p>
        <p className="mb-[30px] flex flex-wrap gap-3">
          <Link href="/directory" className={cn(buttonVariants({ variant: "primary" }))}>
            Search the directory
          </Link>
          <Link href="/data" className={cn(buttonVariants({ variant: "outline" }))}>
            Browse datasets
          </Link>
        </p>
      </div>
    </div>
  );
}
