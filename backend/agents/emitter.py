from __future__ import annotations

import json
from typing import Any, AsyncIterator

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from backend.agents.base import AgentContext, AgentMessage, BaseAgent
from backend.agents.prompt_loader import load_prompt
from backend.agents.structured_output import extract_json_object
from backend.core.llm import LLMClient
from backend.emitter.template_resolver import select_template
from backend.emitter.theme import resolve_theme


class EmittedFiles(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    page_tsx: str = Field(alias="Page.tsx")
    types_ts: str = Field(alias="types.ts")
    api_ts: str = Field(alias="api.ts")


class EmittedPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    files: EmittedFiles
    theme: dict[str, Any] = Field(default_factory=dict)
    support_files: dict[str, str] = Field(default_factory=dict)


class EmitterAgent(BaseAgent):
    def __init__(self, model: str = "emitter-stub") -> None:
        super().__init__(
            agent_id="emitter",
            model=model,
            system_prompt=load_prompt("emitter"),
        )
        self.llm = LLMClient(model)

    @staticmethod
    def _tailwind_present(page_tsx: str) -> bool:
        if "className=" not in page_tsx:
            return False
        utility_hints = ("p-", "m-", "gap-", "text-", "bg-", "border", "rounded", "grid", "flex")
        return any(hint in page_tsx for hint in utility_hints)

    @staticmethod
    def _strict_shadcn_imports_present(page_tsx: str) -> bool:
        required_imports = (
            'from "./components/ui/card"',
            'from "./components/ui/button"',
            'from "./components/ui/badge"',
        )
        return all(hint in page_tsx for hint in required_imports)

    @staticmethod
    def _normalize_support_files(raw: dict[str, Any] | None) -> dict[str, str]:
        normalized: dict[str, str] = {}
        if not isinstance(raw, dict):
            return normalized
        for path, content in raw.items():
            if not isinstance(path, str) or not path.strip() or not isinstance(content, str):
                continue
            clean_path = path if path.startswith("/") else f"/{path}"
            normalized[clean_path] = content
        return normalized

    @staticmethod
    def _default_support_files() -> dict[str, str]:
        return {
            "/lib/utils.ts": """import { type ClassValue, clsx } from \"clsx\";
import { twMerge } from \"tailwind-merge\";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}
""",
            "/components/ui/card.tsx": """import * as React from \"react\";

import { cn } from \"../../lib/utils\";

const Card = React.forwardRef<HTMLDivElement, React.HTMLAttributes<HTMLDivElement>>(
  ({ className, ...props }, ref) => (
    <div ref={ref} className={cn(\"rounded-xl border bg-card text-card-foreground shadow-sm\", className)} {...props} />
  )
);
Card.displayName = \"Card\";

const CardHeader = React.forwardRef<HTMLDivElement, React.HTMLAttributes<HTMLDivElement>>(
  ({ className, ...props }, ref) => <div ref={ref} className={cn(\"flex flex-col space-y-1.5 p-6\", className)} {...props} />
);
CardHeader.displayName = \"CardHeader\";

const CardTitle = React.forwardRef<HTMLParagraphElement, React.HTMLAttributes<HTMLHeadingElement>>(
  ({ className, ...props }, ref) => (
    <h3 ref={ref} className={cn(\"text-2xl font-semibold leading-none tracking-tight\", className)} {...props} />
  )
);
CardTitle.displayName = \"CardTitle\";

const CardDescription = React.forwardRef<HTMLParagraphElement, React.HTMLAttributes<HTMLParagraphElement>>(
  ({ className, ...props }, ref) => <p ref={ref} className={cn(\"text-sm text-muted-foreground\", className)} {...props} />
);
CardDescription.displayName = \"CardDescription\";

const CardContent = React.forwardRef<HTMLDivElement, React.HTMLAttributes<HTMLDivElement>>(
  ({ className, ...props }, ref) => <div ref={ref} className={cn(\"p-6 pt-0\", className)} {...props} />
);
CardContent.displayName = \"CardContent\";

const CardFooter = React.forwardRef<HTMLDivElement, React.HTMLAttributes<HTMLDivElement>>(
  ({ className, ...props }, ref) => <div ref={ref} className={cn(\"flex items-center p-6 pt-0\", className)} {...props} />
);
CardFooter.displayName = \"CardFooter\";

export { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle };
""",
            "/components/ui/button.tsx": """import * as React from \"react\";
import { Slot } from \"@radix-ui/react-slot\";
import { cva, type VariantProps } from \"class-variance-authority\";

import { cn } from \"../../lib/utils\";

const buttonVariants = cva(
  \"inline-flex items-center justify-center whitespace-nowrap rounded-md text-sm font-medium ring-offset-background transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50\",
  {
    variants: {
      variant: {
        default: \"bg-primary text-primary-foreground hover:bg-primary/90\",
        destructive: \"bg-destructive text-destructive-foreground hover:bg-destructive/90\",
        outline: \"border border-input bg-background hover:bg-accent hover:text-accent-foreground\",
        secondary: \"bg-secondary text-secondary-foreground hover:bg-secondary/80\",
        ghost: \"hover:bg-accent hover:text-accent-foreground\",
        link: \"text-primary underline-offset-4 hover:underline\"
      },
      size: {
        default: \"h-10 px-4 py-2\",
        sm: \"h-9 rounded-md px-3\",
        lg: \"h-11 rounded-md px-8\",
        icon: \"h-10 w-10\"
      }
    },
    defaultVariants: {
      variant: \"default\",
      size: \"default\"
    }
  }
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, ...props }, ref) => {
    const Comp = asChild ? Slot : \"button\";
    return <Comp className={cn(buttonVariants({ variant, size, className }))} ref={ref} {...props} />;
  }
);
Button.displayName = \"Button\";

export { Button, buttonVariants };
""",
            "/components/ui/badge.tsx": """import * as React from \"react\";
import { cva, type VariantProps } from \"class-variance-authority\";

import { cn } from \"../../lib/utils\";

const badgeVariants = cva(
  \"inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold transition-colors\",
  {
    variants: {
      variant: {
        default: \"border-transparent bg-primary text-primary-foreground hover:bg-primary/80\",
        secondary: \"border-transparent bg-secondary text-secondary-foreground hover:bg-secondary/80\",
        destructive: \"border-transparent bg-destructive text-destructive-foreground hover:bg-destructive/80\",
        outline: \"text-foreground\"
      }
    },
    defaultVariants: {
      variant: \"default\"
    }
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLDivElement>,
    VariantProps<typeof badgeVariants> {}

function Badge({ className, variant, ...props }: BadgeProps) {
  return <div className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export { Badge, badgeVariants };
""",
        }

    def _support_files_with_defaults(self, raw: dict[str, Any] | None) -> dict[str, str]:
        support_files = self._default_support_files()
        support_files.update(self._normalize_support_files(raw))
        return support_files

    def _guardrail_violations(self, payload: EmittedPayload) -> list[str]:
        violations: list[str] = []
        page_tsx = payload.files.page_tsx
        if not self._tailwind_present(page_tsx):
            violations.append("Page.tsx missing Tailwind utility classes.")
        if not self._strict_shadcn_imports_present(page_tsx):
            violations.append("Page.tsx missing strict shadcn imports from ./components/ui/*.")
        if "function Card(" in page_tsx or "function Button(" in page_tsx or "function Badge(" in page_tsx:
            violations.append("Page.tsx must not define local shadcn primitives.")
        return violations

    def emit(self, ui_plan: dict, ir_payload: dict) -> dict:
        template = select_template(ui_plan)
        theme = resolve_theme()
        ir_snapshot = json.dumps(ir_payload, ensure_ascii=True)

        page_template = """import React from "react";
import { fetchData } from "./api";
import type { GeneratedRecord } from "./types";
import { Badge } from "./components/ui/badge";
import { Button } from "./components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "./components/ui/card";

const IR_SNAPSHOT = __IR_SNAPSHOT__ as const;

type ComponentNode = {
  id: string;
  type: string;
  parent_id?: string | null;
  children?: string[];
  props?: Record<string, unknown>;
};

type LayoutRegion = {
  component_id: string;
  breakpoint?: string;
  position?: string;
  size?: string;
  spacing?: string;
  token_refs?: string[];
};

type Snapshot = {
  component_tree?: {
    root?: string;
    nodes?: ComponentNode[];
  };
  layout?: {
    regions?: LayoutRegion[];
  };
};

const snapshot = IR_SNAPSHOT as unknown as Snapshot;
const nodes = snapshot.component_tree?.nodes ?? [];
const regions = snapshot.layout?.regions ?? [];
const nodesById = new Map<string, ComponentNode>(nodes.map((node) => [node.id, node]));
const layoutById = new Map<string, LayoutRegion>(regions.map((region) => [region.component_id, region]));

const asText = (value: unknown, fallback = ""): string => {
  if (typeof value !== "string") return fallback;
  const trimmed = value.trim();
  return trimmed || fallback;
};

const spacingToGapClass = (spacing?: string): string => {
  if (!spacing) return "gap-4";
  if (spacing.startsWith("space-")) {
    return `gap-${spacing.slice("space-".length)}`;
  }
  return spacing;
};

const sizeToClass = (size?: string): string => {
  switch ((size || "").toLowerCase()) {
    case "full":
      return "w-full";
    case "half":
      return "w-full md:w-1/2";
    case "third":
      return "w-full md:w-1/3";
    default:
      return "w-full";
  }
};

const positionToClass = (position?: string): string => {
  switch ((position || "").toLowerCase()) {
    case "center":
      return "mx-auto";
    case "flow":
      return "";
    default:
      return "";
  }
};

const layoutClassForNode = (nodeId: string): string => {
  const region = layoutById.get(nodeId);
  return [sizeToClass(region?.size), positionToClass(region?.position)].filter(Boolean).join(" ");
};

const renderGenericNode = (nodeId: string): React.ReactNode => {
  const node = nodesById.get(nodeId);
  if (!node) return null;

  const region = layoutById.get(nodeId);
  const children = (node.children ?? []).map((childId) => renderGenericNode(childId)).filter(Boolean);
  const props = typeof node.props === "object" && node.props !== null ? node.props : {};
  const title = asText(props.title, node.id);
  const subtitle = asText(props.subtitle, asText(props.description));
  const propRows = Object.entries(props).filter(([key, value]) => key !== "title" && typeof value === "string");
  const regionTags = [region?.breakpoint, region?.size, region?.position].filter(
    (value): value is string => Boolean(value)
  );
  const tokenRefs = region?.token_refs ?? [];

  if (node.type === "Button") {
    return (
      <div key={node.id} className={layoutClassForNode(node.id)}>
        <Button className="w-full justify-start">{title}</Button>
      </div>
    );
  }

  if (node.type === "Page") {
    return (
      <section key={node.id} className={`grid ${spacingToGapClass(region?.spacing)} ${layoutClassForNode(node.id)}`}>
        {children.length ? children : <div className="text-sm text-slate-600">No child components.</div>}
      </section>
    );
  }

  return (
    <Card key={node.id} className={layoutClassForNode(node.id)}>
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <CardTitle className="text-base">{title}</CardTitle>
          <div className="flex flex-wrap gap-1">
            <Badge variant="outline">{node.type}</Badge>
            {regionTags.map((tag) => (
              <Badge key={`${node.id}-${tag}`} variant="secondary">
                {tag}
              </Badge>
            ))}
          </div>
        </div>
        {subtitle ? <CardDescription>{subtitle}</CardDescription> : null}
      </CardHeader>
      <CardContent className={`grid ${spacingToGapClass(region?.spacing)}`}>
        {children.length ? children : null}
        {!children.length && propRows.length ? (
          <dl className="grid gap-1 text-sm text-slate-600">
            {propRows.map(([key, value]) => (
              <div key={`${node.id}-${key}`} className="flex items-start justify-between gap-3">
                <dt className="font-medium text-slate-700">{key}</dt>
                <dd className="text-right">{String(value)}</dd>
              </div>
            ))}
          </dl>
        ) : null}
        {!children.length && !propRows.length ? (
          <div className="text-sm text-slate-600">Leaf component</div>
        ) : null}
        {tokenRefs.length ? (
          <div className="flex flex-wrap gap-1">
            {tokenRefs.slice(0, 6).map((token) => (
              <Badge key={`${node.id}-token-${token}`} variant="outline">
                {token}
              </Badge>
            ))}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
};

export default function Page() {
  const [rows, setRows] = React.useState<GeneratedRecord[]>([]);
  const [loading, setLoading] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);
  const [calcExpression, setCalcExpression] = React.useState("");
  const [calcResult, setCalcResult] = React.useState("0");
  const [calcError, setCalcError] = React.useState<string | null>(null);

  const loadRows = React.useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await fetchData();
      setRows(Array.isArray(data) ? data : []);
    } catch (err) {
      const message = err instanceof Error ? err.message : "Failed to load data.";
      setRows([]);
      setError(message);
    } finally {
      setLoading(false);
    }
  }, []);

  React.useEffect(() => {
    void loadRows();
  }, [loadRows]);

  const rootId = snapshot.component_tree?.root ?? "page";
  const rootNode = nodesById.get(rootId);
  const pageTitle = asText(
    rootNode && typeof rootNode.props === "object" && rootNode.props ? rootNode.props.title : undefined,
    "__TEMPLATE_TITLE__"
  );
  const rootChildren = rootNode?.children ?? [];

  const isCalculatorMode = React.useMemo(() => {
    const pageSignal = pageTitle.toLowerCase();
    if (pageSignal.includes("calculator")) return true;
    return nodes.some((node) => {
      const props = typeof node.props === "object" && node.props !== null ? node.props : {};
      const title = asText(props.title, node.type).toLowerCase();
      return /calculator|numeric|keypad|operation|result|display|equals|clear/.test(title);
    });
  }, [pageTitle]);

  const evaluateExpression = React.useCallback((raw: string): number => {
    const normalized = raw.replace(/[^0-9+\-*/().]/g, "");
    if (!normalized.trim()) return 0;
    // Controlled sandbox expression evaluation for calculator-like UIs.
    const value = Function(`"use strict"; return (${normalized});`)();
    if (typeof value !== "number" || !Number.isFinite(value)) {
      throw new Error("Invalid expression");
    }
    return value;
  }, []);

  const appendToken = React.useCallback((token: string) => {
    setCalcError(null);
    setCalcExpression((prev) => `${prev}${token}`);
  }, []);

  const applyOperator = React.useCallback((operator: string) => {
    setCalcError(null);
    setCalcExpression((prev) => {
      if (!prev.trim()) return prev;
      return `${prev}${operator}`;
    });
  }, []);

  const clearCalculator = React.useCallback(() => {
    setCalcExpression("");
    setCalcResult("0");
    setCalcError(null);
  }, []);

  const backspaceCalculator = React.useCallback(() => {
    setCalcError(null);
    setCalcExpression((prev) => prev.slice(0, -1));
  }, []);

  const runCalculator = React.useCallback(() => {
    try {
      const value = evaluateExpression(calcExpression);
      const rendered = Number.isInteger(value) ? String(value) : String(Number(value.toFixed(8)));
      setCalcResult(rendered);
      setCalcError(null);
    } catch {
      setCalcError("Invalid expression");
    }
  }, [calcExpression, evaluateExpression]);

  const kindForNode = React.useCallback((node: ComponentNode): string => {
    const props = typeof node.props === "object" && node.props !== null ? node.props : {};
    const title = asText(props.title, node.type).toLowerCase();
    if (/numeric|keypad|digits|number/.test(title)) return "numeric";
    if (/operation|operator|add|subtract|multiply|divide/.test(title)) return "operations";
    if (/equals|equal/.test(title)) return "equals";
    if (/clear|reset/.test(title)) return "clear";
    if (/input|display|result|screen/.test(title)) return "display";
    return "generic";
  }, []);

  const renderCalculatorNode = React.useCallback(
    (nodeId: string): React.ReactNode => {
      const node = nodesById.get(nodeId);
      if (!node) return null;

      const region = layoutById.get(nodeId);
      const props = typeof node.props === "object" && node.props !== null ? node.props : {};
      const title = asText(props.title, node.id);
      const kind = kindForNode(node);
      const tokenRefs = region?.token_refs ?? [];

      if (kind === "numeric") {
        const digits = ["7", "8", "9", "4", "5", "6", "1", "2", "3", "0", "."];
        return (
          <Card key={node.id} className={layoutClassForNode(node.id)}>
            <CardHeader className="pb-2">
              <CardTitle className="text-base">{title}</CardTitle>
            </CardHeader>
            <CardContent className="grid grid-cols-3 gap-2">
              {digits.map((digit) => (
                <Button key={`${node.id}-${digit}`} variant="outline" onClick={() => appendToken(digit)}>
                  {digit}
                </Button>
              ))}
            </CardContent>
          </Card>
        );
      }

      if (kind === "operations") {
        const ops = [
          { label: "+", value: "+" },
          { label: "-", value: "-" },
          { label: "x", value: "*" },
          { label: "/", value: "/" },
        ];
        return (
          <Card key={node.id} className={layoutClassForNode(node.id)}>
            <CardHeader className="pb-2">
              <CardTitle className="text-base">{title}</CardTitle>
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-2">
              {ops.map((op) => (
                <Button key={`${node.id}-${op.value}`} variant="secondary" onClick={() => applyOperator(op.value)}>
                  {op.label}
                </Button>
              ))}
            </CardContent>
          </Card>
        );
      }

      if (kind === "equals") {
        return (
          <Card key={node.id} className={layoutClassForNode(node.id)}>
            <CardHeader className="pb-2">
              <CardTitle className="text-base">{title}</CardTitle>
            </CardHeader>
            <CardContent>
              <Button className="w-full" onClick={runCalculator}>
                =
              </Button>
            </CardContent>
          </Card>
        );
      }

      if (kind === "clear") {
        return (
          <Card key={node.id} className={layoutClassForNode(node.id)}>
            <CardHeader className="pb-2">
              <CardTitle className="text-base">{title}</CardTitle>
            </CardHeader>
            <CardContent className="grid grid-cols-2 gap-2">
              <Button variant="destructive" onClick={clearCalculator}>
                Clear
              </Button>
              <Button variant="outline" onClick={backspaceCalculator}>
                Backspace
              </Button>
            </CardContent>
          </Card>
        );
      }

      if (kind === "display") {
        return (
          <Card key={node.id} className={layoutClassForNode(node.id)}>
            <CardHeader className="pb-2">
              <CardTitle className="text-base">{title}</CardTitle>
              <CardDescription>Live expression and computed result</CardDescription>
            </CardHeader>
            <CardContent className="space-y-2">
              <div className="rounded-md border bg-slate-50 px-3 py-2 font-mono text-sm">
                {calcExpression || "0"}
              </div>
              <div className="rounded-md border bg-slate-950 px-3 py-2 font-mono text-right text-lg text-white">
                {calcResult}
              </div>
              {calcError ? (
                <div className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
                  {calcError}
                </div>
              ) : null}
            </CardContent>
          </Card>
        );
      }

      const generic = renderGenericNode(nodeId);
      if (!generic) return null;
      if (!tokenRefs.length) return generic;
      return (
        <div key={`calculator-fallback-${nodeId}`} className="space-y-2">
          {generic}
          <div className="flex flex-wrap gap-1">
            {tokenRefs.slice(0, 6).map((token) => (
              <Badge key={`${node.id}-token-${token}`} variant="outline">
                {token}
              </Badge>
            ))}
          </div>
        </div>
      );
    },
    [
      appendToken,
      applyOperator,
      backspaceCalculator,
      calcError,
      calcExpression,
      calcResult,
      clearCalculator,
      kindForNode,
      runCalculator,
    ]
  );

  return (
    <main className="mx-auto flex w-full max-w-5xl flex-col gap-6 p-6">
      <Card>
        <CardHeader className="sm:flex-row sm:items-start sm:justify-between sm:gap-4">
          <div className="space-y-1">
            <CardTitle>{pageTitle}</CardTitle>
            <CardDescription>Rendered from ComponentTreeIR + LayoutIR.</CardDescription>
          </div>
          <div className="flex flex-wrap gap-1">
            <Badge variant="secondary">{nodes.length} nodes</Badge>
            <Badge variant="secondary">{regions.length} regions</Badge>
            <Badge variant="outline">{rows.length} rows</Badge>
            {isCalculatorMode ? <Badge>calculator mode</Badge> : null}
          </div>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <Button onClick={() => void loadRows()} disabled={loading}>
              {loading ? "Refreshing..." : "Refresh"}
            </Button>
            <span className="text-sm text-slate-600">Component root: {rootId}</span>
          </div>
          {error ? (
            <div className="rounded-md border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700">
              {error}
            </div>
          ) : null}
          <section className="grid gap-4">
            {rootChildren.length
              ? rootChildren.map((childId) => (isCalculatorMode ? renderCalculatorNode(childId) : renderGenericNode(childId)))
              : rootId
                ? (isCalculatorMode ? renderCalculatorNode(rootId) : renderGenericNode(rootId))
                : <div className="text-sm text-slate-600">No components in IR.</div>}
          </section>
        </CardContent>
      </Card>
    </main>
  );
}
"""

        page_tsx = page_template.replace("__IR_SNAPSHOT__", ir_snapshot).replace("__TEMPLATE_TITLE__", template.title())

        types_ts = """export type GeneratedRecord = Record<string, unknown>;
"""

        api_ts = """import type { GeneratedRecord } from "./types";

export async function fetchData(): Promise<GeneratedRecord[]> {
  return [{ source: "stub" }];
}
"""

        return {
            "files": {"Page.tsx": page_tsx, "types.ts": types_ts, "api.ts": api_ts},
            "support_files": self._default_support_files(),
            "theme": theme,
        }

    def _parse_structured_output(self, llm_output: str) -> EmittedPayload | None:
        payload = extract_json_object(llm_output)
        if payload is None:
            return None

        candidate = payload if "files" in payload else {"files": payload, "theme": {}, "support_files": {}}
        try:
            return EmittedPayload.model_validate(candidate, strict=True)
        except ValidationError:
            return None

    async def execute(self, context: AgentContext) -> AgentMessage:
        ui_plan = context.metadata.get("ui_plan")
        ir_payload = context.metadata.get("ir_payload")
        ui_plan_payload = ui_plan if isinstance(ui_plan, dict) else {}
        ir_payload_data = ir_payload if isinstance(ir_payload, dict) else {}

        llm_prompt = (
            f"{self.system_prompt}\n\n"
            f"Session: {context.session_id}\n"
            "Task: Emit TSX/types/api from IR.\n"
            f"UI plan:\n{json.dumps(ui_plan_payload, ensure_ascii=True)}\n"
            f"IR:\n{json.dumps(ir_payload_data, ensure_ascii=True)}\n\n"
            "Return ONLY JSON with keys:\n"
            '{ "files": { "Page.tsx": string, "types.ts": string, "api.ts": string }, "support_files": object, "theme": object }\n'
            "Page.tsx requirements: use Tailwind utility classes and shadcn-style components "
            "(Card/CardHeader/CardContent/Button/Badge), and import them strictly from "
            '"./components/ui/card", "./components/ui/button", and "./components/ui/badge".\n'
            "Render the page directly from ComponentTreeIR + LayoutIR (no fixed generic template).\n"
            "support_files is optional but recommended and should include path->source entries for those imports.\n"
            "Do not define local Card/Button/Badge component implementations.\n"
            "Do not include markdown fences or commentary."
        )
        llm_output = await self.llm.complete(llm_prompt)
        parsed = self._parse_structured_output(llm_output)
        guardrail_violations: list[str] = []
        if parsed is not None:
            guardrail_violations = self._guardrail_violations(parsed)
            if guardrail_violations:
                emitted = self.emit(ui_plan_payload, ir_payload_data)
                summary = (
                    f"{llm_output}\n\n"
                    "[emitter] Falling back to deterministic emit because output violated Tailwind/shadcn "
                    f"guardrails: {', '.join(guardrail_violations)}"
                )
                source = "deterministic_guardrail_override"
            else:
                emitted = {
                    "files": parsed.files.model_dump(by_alias=True),
                    "support_files": self._support_files_with_defaults(parsed.support_files),
                    "theme": parsed.theme,
                }
                summary = llm_output
                source = "llm_structured"
        else:
            emitted = self.emit(ui_plan_payload, ir_payload_data)
            summary = (
                f"{llm_output}\n\n"
                "[emitter] Falling back to deterministic emit because LLM output was not valid JSON."
            )
            source = "deterministic_fallback"

        return AgentMessage(
            role="assistant",
            content=summary,
            agent_id=self.agent_id,
            metadata={
                "structured_output": {
                    "emitted": emitted,
                    "emit_source": source,
                    "guardrail_violations": guardrail_violations,
                }
            },
        )

    async def stream(self, context: AgentContext) -> AsyncIterator[str]:
        llm_prompt = (
            f"{self.system_prompt}\n\n"
            f"Session: {context.session_id}\n"
            "Task: Stream code emission summary.\n"
            f"IR:\n{context.metadata.get('ir_payload')}\n"
        )
        async for token in self.llm.stream(llm_prompt):
            yield token
