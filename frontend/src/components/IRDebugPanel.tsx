import { useMemo, useState } from "react";

import { useAppStore } from "../store";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Card, CardContent } from "./ui/card";

export function IRDebugPanel() {
  const [open, setOpen] = useState(false);
  const ir = useAppStore((s) => s.ir);
  const irVersion = useAppStore((s) => s.irVersion);
  const latestPatchOp = useAppStore((s) => s.latestPatchOp);
  const lastError = useAppStore((s) => s.lastError);

  const json = useMemo(() => JSON.stringify(ir, null, 2), [ir]);
  const patchJson = useMemo(() => JSON.stringify(latestPatchOp, null, 2), [latestPatchOp]);

  return (
    <Card>
      <Button
        type="button"
        onClick={() => setOpen((v) => !v)}
        variant="ghost"
        className="w-full justify-start rounded-b-none border-b px-3 py-2 text-left text-sm font-semibold"
      >
        IR Debug {open ? "(hide)" : "(show)"}
      </Button>
      {open ? (
        <CardContent className="space-y-3 p-3 text-xs">
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
            <div className="rounded border bg-muted/40 p-2">
              <div className="text-[11px] uppercase text-muted-foreground">IR Version</div>
              <div className="font-semibold">{irVersion}</div>
            </div>
            <div className="rounded border bg-muted/40 p-2 sm:col-span-2">
              <div className="text-[11px] uppercase text-muted-foreground">Last Error</div>
              {lastError ? <Badge variant="destructive">{lastError}</Badge> : <div className="text-muted-foreground">None</div>}
            </div>
          </div>

          <div>
            <div className="mb-1 text-[11px] uppercase text-muted-foreground">Latest Patch Op</div>
            <pre className="max-h-28 overflow-auto rounded border bg-muted/40 p-2">
              {latestPatchOp ? patchJson : "null"}
            </pre>
          </div>

          <div>
            <div className="mb-1 text-[11px] uppercase text-muted-foreground">Current IR</div>
            <pre className="max-h-56 overflow-auto rounded border bg-muted/40 p-2">{json}</pre>
          </div>
        </CardContent>
      ) : null}
    </Card>
  );
}
