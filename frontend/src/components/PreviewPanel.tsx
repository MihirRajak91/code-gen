import { useMemo, useRef, useState } from "react";

import {
  SandpackFileExplorer,
  SandpackLayout,
  SandpackPreview,
  SandpackProvider
} from "@codesandbox/sandpack-react";

import { useAppStore } from "../store";
import { Button } from "./ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "./ui/card";

export function PreviewPanel() {
  const files = useAppStore((s) => s.files);
  const supportFiles = useAppStore((s) => s.supportFiles);
  const previewRootRef = useRef<HTMLDivElement | null>(null);
  const [viewError, setViewError] = useState<string | null>(null);

  const sandpackFiles = useMemo(() => {
    const normalizedSupportFiles = Object.fromEntries(
      Object.entries(supportFiles)
        .filter(([, content]) => typeof content === "string")
        .map(([path, content]) => [path.startsWith("/") ? path : `/${path}`, content])
    );

    return {
      "/App.tsx": files["Page.tsx"],
      "/types.ts": files["types.ts"],
      "/api.ts": files["api.ts"],
      ...normalizedSupportFiles
    };
  }, [files, supportFiles]);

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
    <Card className="flex h-full min-h-0 flex-col overflow-hidden">
      <CardHeader className="flex-row items-center justify-between border-b py-3">
        <CardTitle className="text-sm">Preview</CardTitle>
        <Button type="button" onClick={onOpenInNewTab} variant="outline" size="sm">
          View
        </Button>
      </CardHeader>
      <CardContent className="flex min-h-0 flex-1 flex-col p-3">
        {viewError ? <div className="mb-2 text-xs text-destructive">{viewError}</div> : null}
        <div ref={previewRootRef} className="min-h-0 flex-1 overflow-hidden rounded-lg border">
          <SandpackProvider
            template="react-ts"
            files={sandpackFiles}
            customSetup={{
              dependencies: {
                "@radix-ui/react-slot": "^1.2.4",
                "class-variance-authority": "^0.7.1",
                clsx: "^2.1.1",
                "tailwind-merge": "^3.5.0"
              }
            }}
            options={{
              recompileMode: "immediate",
              recompileDelay: 200
            }}
          >
            <SandpackLayout style={{ height: "100%" }}>
              <SandpackFileExplorer style={{ maxWidth: 220 }} />
              <SandpackPreview style={{ height: "100%" }} showOpenInCodeSandbox showRefreshButton />
            </SandpackLayout>
          </SandpackProvider>
        </div>
      </CardContent>
    </Card>
  );
}
