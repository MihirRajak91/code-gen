import { useEffect, useMemo, useState } from "react";

import Editor from "@monaco-editor/react";

import { useAppStore } from "../store";
import type { FileName } from "../types";
import { Button } from "./ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "./ui/card";
import { Input } from "./ui/input";
import { cn } from "../lib/utils";

const tabs: FileName[] = ["Page.tsx", "types.ts", "api.ts"];
const DEFAULT_SUPPORT_FILTER_THRESHOLD = 6;

const languageByFile: Record<FileName, string> = {
  "Page.tsx": "typescript",
  "types.ts": "typescript",
  "api.ts": "typescript"
};

const languageByPath = (path: string): string => {
  if (path.endsWith(".tsx") || path.endsWith(".ts")) return "typescript";
  if (path.endsWith(".json")) return "json";
  if (path.endsWith(".md")) return "markdown";
  return "plaintext";
};

const shortName = (path: string): string => {
  const parts = path.split("/").filter(Boolean);
  if (!parts.length) return path;
  if (parts.length === 1) return parts[0];
  const tail = parts.slice(-2).join("/");
  return tail.length > 26 ? parts[parts.length - 1] : tail;
};

export function EditorPanel() {
  const sessionId = useAppStore((s) => s.sessionId);
  const files = useAppStore((s) => s.files);
  const supportFiles = useAppStore((s) => s.supportFiles);
  const activeFile = useAppStore((s) => s.activeFile);
  const setActiveFile = useAppStore((s) => s.setActiveFile);
  const updateFile = useAppStore((s) => s.updateFile);
  const updateSupportFile = useAppStore((s) => s.updateSupportFile);
  const [activeSupportFile, setActiveSupportFile] = useState<string | null>(null);
  const [supportFilter, setSupportFilter] = useState("");
  const [supportFilterThreshold, setSupportFilterThreshold] = useState(DEFAULT_SUPPORT_FILTER_THRESHOLD);
  const [hydratedSessionId, setHydratedSessionId] = useState<string | null>(null);

  const supportFilePaths = useMemo(
    () => Object.keys(supportFiles).sort((a, b) => a.localeCompare(b)),
    [supportFiles]
  );
  const filteredSupportFilePaths = useMemo(() => {
    const query = supportFilter.trim().toLowerCase();
    if (!query) return supportFilePaths;
    return supportFilePaths.filter((path) => path.toLowerCase().includes(query));
  }, [supportFilePaths, supportFilter]);

  useEffect(() => {
    if (typeof window === "undefined") return;
    const filterKey = `codegen:support-filter:${sessionId}`;
    const thresholdKey = `codegen:support-filter-threshold:${sessionId}`;
    const storedFilter = window.localStorage.getItem(filterKey);
    const storedThreshold = window.localStorage.getItem(thresholdKey);
    const parsedThreshold = Number.parseInt(storedThreshold ?? "", 10);

    setSupportFilter(storedFilter ?? "");
    setSupportFilterThreshold(
      Number.isFinite(parsedThreshold) && parsedThreshold >= 0
        ? parsedThreshold
        : DEFAULT_SUPPORT_FILTER_THRESHOLD
    );
    setHydratedSessionId(sessionId);
  }, [sessionId]);

  useEffect(() => {
    if (typeof window === "undefined" || hydratedSessionId !== sessionId) return;
    const filterKey = `codegen:support-filter:${sessionId}`;
    const thresholdKey = `codegen:support-filter-threshold:${sessionId}`;
    window.localStorage.setItem(filterKey, supportFilter);
    window.localStorage.setItem(thresholdKey, String(supportFilterThreshold));
  }, [hydratedSessionId, sessionId, supportFilter, supportFilterThreshold]);

  useEffect(() => {
    if (!supportFilePaths.length && activeSupportFile) {
      setActiveSupportFile(null);
      return;
    }
    if (activeSupportFile && !supportFiles[activeSupportFile]) {
      setActiveSupportFile(null);
    }
  }, [activeSupportFile, supportFilePaths, supportFiles]);

  const isSupportActive = Boolean(activeSupportFile && supportFiles[activeSupportFile]);
  const editorPath = isSupportActive ? activeSupportFile! : activeFile;
  const editorLanguage = isSupportActive ? languageByPath(editorPath) : languageByFile[activeFile];
  const editorValue = isSupportActive ? supportFiles[editorPath] : files[activeFile];

  return (
    <Card className="flex h-full min-h-0 flex-col overflow-hidden">
      <CardHeader className="border-b px-3 py-2">
        <div className="flex flex-col gap-2">
          <div className="flex items-center justify-between gap-2">
            <CardTitle className="text-sm">Code Editor</CardTitle>
            <div className="flex items-center gap-1">
              {tabs.map((tab) => (
                <Button
                  key={tab}
                  type="button"
                  size="sm"
                  variant={!isSupportActive && activeFile === tab ? "secondary" : "ghost"}
                  className={cn(!isSupportActive && activeFile === tab && "border")}
                  onClick={() => {
                    setActiveSupportFile(null);
                    setActiveFile(tab);
                  }}
                >
                  {tab}
                </Button>
              ))}
            </div>
          </div>
          <div className="flex items-center gap-2 overflow-x-auto pb-1">
            <span className="text-[11px] font-medium text-muted-foreground">Support files</span>
            <div className="flex items-center gap-1">
              <span className="text-[11px] text-muted-foreground">Filter after</span>
              <Input
                type="number"
                min={0}
                value={supportFilterThreshold}
                onChange={(event) => {
                  const parsed = Number.parseInt(event.target.value, 10);
                  setSupportFilterThreshold(Number.isFinite(parsed) && parsed >= 0 ? parsed : 0);
                }}
                className="h-7 w-14 px-2 text-[11px]"
              />
            </div>
            {supportFilePaths.length > supportFilterThreshold ? (
              <Input
                value={supportFilter}
                onChange={(event) => setSupportFilter(event.target.value)}
                placeholder="Filter..."
                className="h-7 w-36 text-[11px]"
              />
            ) : null}
            {filteredSupportFilePaths.length ? (
              filteredSupportFilePaths.map((path) => (
                <Button
                  key={path}
                  type="button"
                  size="sm"
                  variant={activeSupportFile === path ? "secondary" : "ghost"}
                  className={cn("h-7 px-2 text-[11px]", activeSupportFile === path && "border")}
                  onClick={() => setActiveSupportFile(path)}
                  title={path}
                >
                  {shortName(path)}
                </Button>
              ))
            ) : supportFilePaths.length ? (
              <span className="text-[11px] text-muted-foreground">no matches</span>
            ) : (
              <span className="text-[11px] text-muted-foreground">none</span>
            )}
          </div>
        </div>
      </CardHeader>
      <CardContent className="min-h-0 flex-1 p-0">
        <Editor
          path={editorPath}
          language={editorLanguage}
          value={editorValue}
          onChange={(value) => {
            const next = value ?? "";
            if (isSupportActive) {
              updateSupportFile(editorPath, next);
              return;
            }
            updateFile(activeFile, next);
          }}
          options={{
            minimap: { enabled: false },
            automaticLayout: true,
            fontSize: 13,
            scrollBeyondLastLine: false
          }}
          theme="vs-light"
        />
      </CardContent>
    </Card>
  );
}
