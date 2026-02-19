import { useMemo } from "react";

import {
  SandpackFileExplorer,
  SandpackLayout,
  SandpackPreview,
  SandpackProvider
} from "@codesandbox/sandpack-react";

import { useAppStore } from "../store";

export function PreviewPanel() {
  const files = useAppStore((s) => s.files);

  const sandpackFiles = useMemo(
    () => ({
      "/App.tsx": files["Page.tsx"],
      "/types.ts": files["types.ts"],
      "/api.ts": files["api.ts"]
    }),
    [files]
  );

  return (
    <div className="flex h-full min-h-0 flex-col rounded border bg-white p-3">
      <h2 className="mb-2 text-sm font-semibold">Preview</h2>
      <div className="min-h-0 flex-1 overflow-hidden rounded border">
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
            <SandpackPreview style={{ height: "100%" }} showOpenInCodeSandbox={false} showRefreshButton />
          </SandpackLayout>
        </SandpackProvider>
      </div>
    </div>
  );
}
