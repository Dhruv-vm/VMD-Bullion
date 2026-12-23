import { Suspense } from "react";
import { LoadingScreen } from "../components/bullion/Loader";
import { RatesPage } from "../components/bullion/RatesPage";
import { getSite } from "../lib/server/site-data";

export const dynamic = "force-dynamic";

async function Site() {
  return <RatesPage initial={await getSite()} />;
}

/** Built on the server with everything in it. The loader shows only while the server is still fetching. */
export default function Page() {
  return (
    <Suspense fallback={<LoadingScreen />}>
      <Site />
    </Suspense>
  );
}
