import { useEffect, useState } from "react";
import { fetchAnomalies, fetchModelHealth, fetchProposals, type Worklist } from "../api";
import { useLoad, type Load } from "../shell/useLoad";
import { ActivityCard, AlertsCard, ReorderCard } from "./BottomCards";
import { CoverageGauge } from "./CoverageGauge";
import { DemandChart } from "./DemandChart";
import { Kpis } from "./Kpis";
import type { ChampionModel } from "./model";

interface Props {
  store: string;
  model: Load<ChampionModel>;
  worklist: Load<Worklist>;
}

export function Dashboard({ store, model, worklist }: Props) {
  const health = useLoad((s) => fetchModelHealth(s), []);
  const anomalies = useLoad((s) => fetchAnomalies(store, 50, s), [store]);
  const proposals = useLoad((s) => fetchProposals(store, 5, s), [store]);

  const items = worklist.data?.items ?? [];
  const topSku = items.find((i) => i.should_order)?.sku_id ?? items[0]?.sku_id;
  const [sku, setSku] = useState<string | undefined>(topSku);
  useEffect(() => setSku(topSku), [topSku]);

  const w = worklist.data;
  const subline = w
    ? w.total_to_order > 0
      ? `${w.total_to_order} of ${w.skus_checked} SKUs at ${store} are due for replenishment`
      : `All ${w.skus_checked} SKUs at ${store} are covered by the current policy`
    : worklist.error
      ? `The worklist for ${store} did not load`
      : `Loading the worklist for ${store}`;

  return (
    <div className="rise flex flex-col gap-4 lg:gap-[22px]">
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-3 lg:grid-cols-[478fr_382fr_382fr_382fr] lg:gap-5">
        <div className="pt-1 pb-2 sm:col-span-3 lg:col-span-1 lg:pt-[38px] lg:pl-0.5">
          <h1 className="text-[24px] leading-tight font-medium tracking-[-0.015em] text-balance text-text lg:text-[28px]">
            Store {store}
          </h1>
          <p className="mt-2 text-[13.5px] text-pretty text-text-2 lg:mt-3">{subline}</p>
          {worklist.error && <button type="button" className="mt-2 text-blue-deep underline" onClick={worklist.reload}>Retry worklist</button>}
        </div>
        <Kpis worklist={worklist} store={store} />
      </div>

      <div className="grid grid-cols-1 gap-4 lg:grid-cols-[1050fr_613fr] lg:gap-[22px]">
        <DemandChart store={store} skus={items.map((i) => i.sku_id)} sku={sku} onSku={setSku} pending={worklist.loading} />
        <CoverageGauge model={model} health={health} />
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3 lg:gap-[22px] [&>*]:lg:h-[359px]">
        <ActivityCard model={model} anomalies={anomalies} proposals={proposals} store={store} />
        <AlertsCard worklist={worklist} anomalies={anomalies} health={health} store={store} />
        <div className="md:col-span-2 lg:col-span-1 [&>section]:h-full">
          <ReorderCard worklist={worklist} store={store} />
        </div>
      </div>
    </div>
  );
}
