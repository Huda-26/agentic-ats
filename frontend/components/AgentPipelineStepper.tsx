'use client'

import { CheckCircle2, Clock, Cpu, Loader2, ShieldCheck } from 'lucide-react'

const AGENT_PIPELINE = [
  { name: 'PlannerAgent', label: 'Plan & Caps' },
  { name: 'ExtractorAgent', label: 'JD Criteria' },
  { name: 'RetrieverAgent', label: 'BM25 + FAISS + RRF' },
  { name: 'RankerAgent', label: 'Top-50 Rerank & Explain' },
  { name: 'CriticAgent', label: 'Span & Stuffing Audit' },
  { name: 'ComplianceAgent', label: 'PII & Policy Guard' },
]

interface AgentPipelineStepperProps {
  steps: any[]
  streaming?: boolean
}

export function AgentPipelineStepper({ steps, streaming = false }: AgentPipelineStepperProps) {
  const byAgent = new Map<string, any>()
  for (const s of steps) {
    byAgent.set(s.agent_name, s)
  }

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-500 dark:text-slate-400">
        <span className="inline-flex items-center gap-1.5 font-mono font-semibold text-indigo-700 dark:text-indigo-300 bg-indigo-50 dark:bg-indigo-950/50 px-2.5 py-0.5 rounded-full">
          <ShieldCheck className="w-3.5 h-3.5" /> LangGraph StateGraph · 6 Agents
        </span>
        <span className="font-mono">FAISS IndexFlatIP + Hugging Face Cross-Encoder</span>
      </div>
      {/* Horizontal 6-Agent Visual Node Track */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5">
        {AGENT_PIPELINE.map((node, idx) => {
          const doneStep = byAgent.get(node.name)
          const isNextActive = streaming && !doneStep && idx === steps.length
          return (
            <div
              key={node.name}
              className={`rounded-xl border p-3 transition-all ${
                doneStep
                  ? 'bg-emerald-50/70 dark:bg-emerald-950/30 border-emerald-200 dark:border-emerald-800'
                  : isNextActive
                  ? 'bg-indigo-50/80 dark:bg-indigo-950/40 border-indigo-300 dark:border-indigo-700 ring-1 ring-indigo-400/30'
                  : 'bg-slate-50/70 dark:bg-slate-800/40 border-slate-200 dark:border-slate-800 opacity-70'
              }`}
            >
              <div className="flex items-center justify-between mb-1">
                <span className="font-mono text-[10px] font-bold text-slate-400">0{idx + 1}</span>
                {doneStep ? (
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
                ) : isNextActive ? (
                  <Loader2 className="w-3.5 h-3.5 text-indigo-600 animate-spin" />
                ) : (
                  <Clock className="w-3.5 h-3.5 text-slate-400" />
                )}
              </div>
              <div className="text-xs font-semibold text-slate-900 dark:text-slate-100 truncate">
                {node.name.replace('Agent', '')}
              </div>
              <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate">{node.label}</div>
              {doneStep && (
                <div className="mt-1.5 font-mono text-[10px] text-emerald-700 dark:text-emerald-300">
                  {doneStep.latency_ms}ms · {doneStep.tokens} tok
                </div>
              )}
            </div>
          )
        })}
      </div>

      {/* Structured Step Breakdown (no raw JSON wall) */}
      {steps.length > 0 && (
        <div className="space-y-2">
          {steps.map((st: any) => {
            const summaryEntries = Object.entries(st.output_summary || {}).slice(0, 5)
            return (
              <div
                key={st.step_index}
                className="rounded-xl border border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900/70 p-3.5 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <span className="px-2 py-0.5 rounded-md bg-indigo-50 dark:bg-indigo-950 text-indigo-700 dark:text-indigo-300 font-semibold">
                      {st.agent_name}
                    </span>
                    <span className="text-slate-400">→</span>
                    <span className="font-mono text-[11px] font-semibold text-emerald-700 dark:text-emerald-400">
                      {st.state}
                    </span>
                  </div>
                  <div className="flex items-center gap-3 font-mono text-[11px] text-slate-500">
                    <span>{st.latency_ms} ms</span>
                    <span>{st.tokens} tok</span>
                    {st.input_hash && <span className="text-slate-400">#{st.input_hash.slice(0, 8)}</span>}
                  </div>
                </div>

                {st.tool_calls?.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 mt-2">
                    {st.tool_calls.map((tc: any, i: number) => (
                      <span
                        key={i}
                        className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 font-mono text-[10px]"
                      >
                        <Cpu className="w-2.5 h-2.5 text-indigo-500" />
                        {tc.tool} ({tc.latency_ms}ms)
                      </span>
                    ))}
                  </div>
                )}

                {summaryEntries.length > 0 && (
                  <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 mt-2.5 pt-2 border-t border-slate-100 dark:border-slate-800">
                    {summaryEntries.map(([k, v]) => (
                      <div key={k} className="truncate">
                        <span className="text-[10px] uppercase tracking-wider text-slate-400">{k.replace(/_/g, ' ')}: </span>
                        <span className="font-mono text-[11px] text-slate-700 dark:text-slate-300">
                          {Array.isArray(v) ? (v.length ? v.join(', ') : 'none') : String(v)}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}
