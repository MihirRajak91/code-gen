import Editor from "@monaco-editor/react";

import { useAppStore } from "../store";
import type { FileName } from "../types";

const tabs: FileName[] = ["Page.tsx", "types.ts", "api.ts"];

const languageByFile: Record<FileName, string> = {
  "Page.tsx": "typescript",
  "types.ts": "typescript",
  "api.ts": "typescript"
};

export function EditorPanel() {
  const files = useAppStore((s) => s.files);
  const activeFile = useAppStore((s) => s.activeFile);
  const setActiveFile = useAppStore((s) => s.setActiveFile);
  const updateFile = useAppStore((s) => s.updateFile);

  return (
    <div className="flex h-full min-h-0 flex-col overflow-hidden rounded border bg-white">
      <div className="flex border-b">
        {tabs.map((tab) => (
          <button
            key={tab}
            type="button"
            onClick={() => setActiveFile(tab)}
            className={`px-3 py-2 text-sm ${activeFile === tab ? "bg-slate-200" : "bg-white"}`}
          >
            {tab}
          </button>
        ))}
      </div>
      <div className="min-h-0 flex-1">
        <Editor
          path={activeFile}
          language={languageByFile[activeFile]}
          value={files[activeFile]}
          onChange={(value) => updateFile(activeFile, value ?? "")}
          options={{
            minimap: { enabled: false },
            automaticLayout: true,
            fontSize: 13,
            scrollBeyondLastLine: false
          }}
          theme="vs-light"
        />
      </div>
    </div>
  );
}
