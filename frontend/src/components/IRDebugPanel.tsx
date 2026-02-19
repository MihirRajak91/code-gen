import { useMemo, useState } from "react";

import { useAppStore } from "../store";

export function IRDebugPanel() {
  const [open, setOpen] = useState(false);
  const ir = useAppStore((s) => s.ir);
  const irVersion = useAppStore((s) => s.irVersion);
  const latestPatchOp = useAppStore((s) => s.latestPatchOp);
  const lastError = useAppStore((s) => s.lastError);

  const json = useMemo(() => JSON.stringify(ir, null, 2), [ir]);
  const patchJson = useMemo(() => JSON.stringify(latestPatchOp, null, 2), [latestPatchOp]);

  return (
    <div className="rounded border bg-white">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="w-full border-b px-3 py-2 text-left text-sm font-semibold"
      >
        IR Debug {open ? "(hide)" : "(show)"}
      </button>
      {open ? (
        <div className="space-y-3 p-3 text-xs">
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <div className="rounded border bg-slate-50 p-2">
              <div className="text-[11px] uppercase text-slate-500">IR Version</div>
              <div className="font-semibold text-slate-900">{irVersion}</div>
            </div>
            <div className="rounded border bg-slate-50 p-2 sm:col-span-2">
              <div className="text-[11px] uppercase text-slate-500">Last Error</div>
              <div className={lastError ? "font-medium text-rose-700" : "text-slate-500"}>
                {lastError || "None"}
              </div>
            </div>
          </div>

          <div>
            <div className="mb-1 text-[11px] uppercase text-slate-500">Latest Patch Op</div>
            <pre className="max-h-28 overflow-auto rounded border bg-slate-50 p-2">
              {latestPatchOp ? patchJson : "null"}
            </pre>
          </div>

          <div>
            <div className="mb-1 text-[11px] uppercase text-slate-500">Current IR</div>
            <pre className="max-h-56 overflow-auto rounded border bg-slate-50 p-2">{json}</pre>
          </div>
        </div>
      ) : null}
    </div>
  );
}
