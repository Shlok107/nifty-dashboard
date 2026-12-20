import type { ModuleOf } from "@/lib/types";
import { Calendar, NewsList, useView } from "./News";

const VIEWS = ["Headlines", "Calendar"] as const;

export function M08International({ module, query }: { module: ModuleOf<"international">; query: string }) {
  const [view, tabs] = useView(VIEWS, "International view");
  return (
    <>
      <div className="mb-2">{tabs}</div>
      {view === "Headlines" ? <NewsList items={module.data.news} query={query} regions /> : <Calendar events={module.data.calendar} query={query} />}
    </>
  );
}
