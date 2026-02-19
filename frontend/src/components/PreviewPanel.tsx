import { useMemo, useRef, useState } from "react";

import {
  SandpackFileExplorer,
  SandpackLayout,
  SandpackPreview,
  SandpackProvider
} from "@codesandbox/sandpack-react";

import { useAppStore } from "../store";

export function PreviewPanel() {
  const files = useAppStore((s) => s.files);
  const previewRootRef = useRef<HTMLDivElement | null>(null);
  const [viewError, setViewError] = useState<string | null>(null);

  const sandpackFiles = useMemo(
    () => ({
      "/App.tsx": files["Page.tsx"],
      "/types.ts": files["types.ts"],
      "/api.ts": files["api.ts"]
    }),
    [files]
  );

  const onOpenInNewTab = () => {
    const iframe = previewRootRef.current?.querySelector("iframe");
    const src = iframe?.getAttribute("src") || iframe?.getAttribute("data-src") || "";
    if (!src || src === "about:blank") {
      setViewError("Preview is not ready yet. Generate first, then click View.");
      return;
    }
    setViewError(null);
    window.open(src, "_blank", "noopener,noreferrer");
  };

  return (
    <div className="flex h-full min-h-0 flex-col rounded border bg-white p-3">
      <div className="mb-2 flex items-center justify-between">
        <h2 className="text-sm font-semibold">Preview</h2>
        <button
          type="button"
          onClick={onOpenInNewTab}
          className="rounded border px-2 py-1 text-xs text-slate-700 hover:bg-slate-100"
        >
          View
        </button>
      </div>
      {viewError ? <div className="mb-2 text-xs text-rose-700">{viewError}</div> : null}
      <div ref={previewRootRef} className="min-h-0 flex-1 overflow-hidden rounded border">
        <SandpackProvider
          template="react-ts"
          files={sandpackFiles}
          options={{
            recompileMode: "immediate",
            recompileDelay: 200
          }}
        >
          <SandpackLayout style={{ height: "100%" }}>
            <SandpackFileExplorer style={{ maxWidth: 200 }} />
            <SandpackPreview style={{ height: "100%" }} showOpenInCodeSandbox showRefreshButton />
          </SandpackLayout>
        </SandpackProvider>
      </div>
    </div>
  );
}
