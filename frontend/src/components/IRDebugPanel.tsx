import { useMemo, useState } from "react";

import { useAppStore } from "../store";

export function IRDebugPanel() {
  const [open, setOpen] = useState(false);
  const ir = useAppStore((s) => s.ir);

  const json = useMemo(() => JSON.stringify(ir, null, 2), [ir]);

  return (
    <div className="rounded border bg-white">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        className="w-full border-b px-3 py-2 text-left text-sm font-semibold"
      >
        IR Debug {open ? "(hide)" : "(show)"}
      </button>
      {open ? <pre className="max-h-56 overflow-auto p-3 text-xs">{json}</pre> : null}
    </div>
  );
}
