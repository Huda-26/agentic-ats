'use client'

import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { AppShell } from '@/components/AppShell'
import { getEvalResultsApi, getHealthApi, getModelCardApi, listHumanQrelsApi, listModelsApi } from '@/lib/api'
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Legend } from 'recharts'
import { AlertTriangle, CheckCircle2, Cpu, FileText, Layers, X } from 'lucide-react'

export default function ModelsAndEvalPage() {
  const [selectedModelId, setSelectedModelId] = useState<string | null>(null)

  const { data: healthData } = useQuery({ queryKey: ['health'], queryFn: getHealthApi })
  const { data: models, isLoading: mLoading } = useQuery({ queryKey: ['models'], queryFn: listModelsApi })
  const { data: card } = useQuery({
    queryKey: ['model-card', selectedModelId],
    queryFn: () => getModelCardApi(selectedModelId!),
    enabled: Boolean(selectedModelId),
  })
  const { data: evalData, isLoading: eLoading } = useQuery({ queryKey: ['eval-results'], queryFn: getEvalResultsApi })
  const { data: humanEval } = useQuery({ queryKey: ['human-qrels'], queryFn: listHumanQrelsApi })

  const chartData = evalData?.available
    ? ['bm25', 'dense', 'hybrid', 'hybrid_rerank'].map((v) => ({
        variant: v,
        'nDCG@10': evalData.splits.all[v].ndcg10.mean,
        'Recall@50': evalData.splits.all[v].recall50.mean,
        MRR: evalData.splits.all[v].mrr.mean,
      }))
    : []

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-lg font-bold text-slate-900 dark:text-white font-heading">Models &amp; Retrieval Evaluation</h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Runtime model registry, measured rolling p95 latency, model cards, and 4-ablation nDCG@10 / Recall@50 benchmarks.
            </p>
          </div>
        </div>

        {/* Runtime Technology Stack */}
        <section className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2 font-heading">
              <Layers className="w-4 h-4 text-indigo-600 dark:text-indigo-400" /> Runtime Technology Stack
            </h2>
            <span className="font-mono text-[11px] px-2 py-0.5 rounded-full bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 font-semibold">
              {healthData?.stack?.database_details?.is_postgres ? 'PostgreSQL Active' : 'PostgreSQL Ready (SQLite Fallback)'}
            </span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 text-xs">
            {[
              ['Frontend', healthData?.stack?.frontend || 'React.js (React 18 + Next.js 15)'],
              ['Backend', healthData?.stack?.backend || 'Python + FastAPI'],
              ['Database', healthData?.stack?.database || 'PostgreSQL (SQLAlchemy + psycopg + Alembic)'],
              ['Vector Search', healthData?.stack?.vector_search || 'FAISS (faiss-IndexFlatIP)'],
              ['Agent Framework', healthData?.stack?.agent_framework || 'LangGraph (StateGraph + MemorySaver)'],
              ['AI Models', healthData?.stack?.ai_models || 'Hugging Face (BAAI/bge-small-en-v1.5 + MS MARCO MiniLM)'],
            ].map(([lbl, val]) => (
              <div key={lbl} className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/50 p-3">
                <div className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">{lbl}</div>
                <div className="font-mono text-xs font-medium text-slate-800 dark:text-slate-200 mt-1 break-words">{val}</div>
              </div>
            ))}
          </div>
        </section>

        {/* Model Registry */}
        <section className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2 font-heading">
                <Cpu className="w-4 h-4 text-indigo-600 dark:text-indigo-400" /> Model Registry (/api/v1/models)
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Measured rolling p95 latency from logged invocations, offline fallback wiring, and inspectable model cards.
              </p>
            </div>
          </div>

          {mLoading ? (
            <div className="space-y-2 animate-pulse">
              {[...Array(4)].map((_, i) => (
                <div key={i} className="h-10 bg-slate-100 dark:bg-slate-800 rounded-lg" />
              ))}
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs border-collapse">
                <thead className="bg-slate-50 dark:bg-slate-900/80 border-b border-slate-200 dark:border-slate-800 text-slate-500 dark:text-slate-400">
                  <tr>
                    <th className="py-2.5 px-3 font-semibold">Model ID</th>
                    <th className="py-2.5 px-3 font-semibold">Task</th>
                    <th className="py-2.5 px-3 font-semibold">Version / Licence</th>
                    <th className="py-2.5 px-3 font-semibold">p95 Latency</th>
                    <th className="py-2.5 px-3 font-semibold">Fallback</th>
                    <th className="py-2.5 px-3 font-semibold">Status</th>
                    <th className="py-2.5 px-3 text-right font-semibold">Card</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                  {(models || []).map((m) => (
                    <tr key={m.id} className="hover:bg-indigo-50/30 dark:hover:bg-indigo-950/20 transition-colors">
                      <td className="py-2.5 px-3 font-mono font-semibold text-slate-900 dark:text-white">{m.id}</td>
                      <td className="py-2.5 px-3 text-slate-600 dark:text-slate-300">{m.task}</td>
                      <td className="py-2.5 px-3 text-slate-600 dark:text-slate-300">
                        v{m.version} · {m.licence} {m.dimensions ? `· ${m.dimensions}d` : ''}
                      </td>
                      <td className="py-2.5 px-3 font-mono tabular-nums text-slate-800 dark:text-slate-200">
                        {m.p95_latency_ms !== null ? `${m.p95_latency_ms} ms` : '—'}
                      </td>
                      <td className="py-2.5 px-3 font-mono text-[11px] text-slate-500 dark:text-slate-400">{m.fallback || '—'}</td>
                      <td className="py-2.5 px-3">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                            m.status === 'available'
                              ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300'
                              : m.status === 'fallback_active'
                              ? 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300'
                              : 'bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300'
                          }`}
                        >
                          {m.status}
                        </span>
                      </td>
                      <td className="py-2.5 px-3 text-right">
                        <button
                          type="button"
                          onClick={() => setSelectedModelId(m.id)}
                          className="inline-flex items-center gap-1 text-indigo-600 dark:text-indigo-400 hover:underline font-semibold"
                        >
                          <FileText className="w-3.5 h-3.5" /> Card
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>

        {/* Evaluation Results */}
        <section className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5">
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white mb-3 font-heading">
            Offline Retrieval &amp; Ranking Evaluation
          </h2>
          {eLoading ? (
            <div className="h-56 bg-slate-100 dark:bg-slate-800 rounded-xl animate-pulse" />
          ) : !evalData?.available ? (
            <div className="rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 p-8 text-center text-sm text-slate-600 dark:text-slate-400">
              No evaluation results yet — run <code className="bg-white dark:bg-slate-800 px-2 py-0.5 rounded border border-slate-200 dark:border-slate-700">eval/scripts/run_eval.py</code> to generate <code>eval/results/summary.json</code>.
            </div>
          ) : (
            <div className="space-y-5">
              <div className="rounded-xl bg-amber-50 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 p-3 text-xs text-amber-900 dark:text-amber-300 flex items-center gap-2 font-medium">
                <AlertTriangle className="w-4 h-4 shrink-0 text-amber-600 dark:text-amber-400" />
                {evalData.label}
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
                <div className="lg:col-span-7 overflow-x-auto">
                  <div className="text-xs font-semibold text-slate-700 dark:text-slate-300 mb-2">
                    All Queries (J01–J06) — 4 Ablations with 95% Bootstrap CIs
                  </div>
                  <table className="w-full text-left text-xs border-collapse">
                    <thead className="bg-slate-50 dark:bg-slate-900/80 border-b border-slate-200 dark:border-slate-800 text-slate-500 dark:text-slate-400">
                      <tr>
                        <th className="py-2 px-3 font-semibold">Variant</th>
                        <th className="py-2 px-3 font-semibold">nDCG@10 (95% CI)</th>
                        <th className="py-2 px-3 font-semibold">Recall@50 (95% CI)</th>
                        <th className="py-2 px-3 font-semibold">MRR (95% CI)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                      {['bm25', 'dense', 'hybrid', 'hybrid_rerank'].map((v) => {
                        const row = evalData.splits.all[v]
                        return (
                          <tr key={v} className={v === 'hybrid_rerank' ? 'bg-indigo-50/40 dark:bg-indigo-950/20' : ''}>
                            <td className="py-2.5 px-3 font-mono font-semibold text-slate-900 dark:text-white">{v}</td>
                            <td className="py-2.5 px-3 font-mono tabular-nums text-slate-700 dark:text-slate-200">
                              {row.ndcg10.mean.toFixed(4)} [{row.ndcg10.ci95[0].toFixed(3)}, {row.ndcg10.ci95[1].toFixed(3)}]
                            </td>
                            <td className="py-2.5 px-3 font-mono tabular-nums text-slate-700 dark:text-slate-200">
                              {row.recall50.mean.toFixed(4)} [{row.recall50.ci95[0].toFixed(3)}, {row.recall50.ci95[1].toFixed(3)}]
                            </td>
                            <td className="py-2.5 px-3 font-mono tabular-nums text-slate-700 dark:text-slate-200">
                              {row.mrr.mean.toFixed(4)} [{row.mrr.ci95[0].toFixed(3)}, {row.mrr.ci95[1].toFixed(3)}]
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                  <div className="mt-3 text-xs text-slate-600 dark:text-slate-400">
                    Test split (J04–J06) relative nDCG@10 gain:{' '}
                    <strong className="font-mono text-emerald-600 dark:text-emerald-400">
                      +{evalData.splits.test.significance_hybrid_rerank_vs_bm25.relative_ndcg10_gain_pct}%
                    </strong>{' '}
                    (p={evalData.splits.test.significance_hybrid_rerank_vs_bm25.paired_bootstrap_p}) ·
                    Injections quarantined:{' '}
                    <strong className="font-mono text-slate-900 dark:text-white">
                      {evalData.traps.injections_quarantined}/{evalData.traps.injections_total}
                    </strong>{' '}
                    · Stuffers flagged:{' '}
                    <strong className="font-mono text-slate-900 dark:text-white">
                      {evalData.traps.stuffers_flagged}/{evalData.traps.stuffers_total}
                    </strong>{' '}
                    · Query p95 latency:{' '}
                    <strong className="font-mono text-slate-900 dark:text-white">{evalData.latency.p95_ms} ms</strong>
                  </div>
                </div>

                <div className="lg:col-span-5 h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData}>
                      <XAxis dataKey="variant" tick={{ fontSize: 11, fill: '#94a3b8' }} />
                      <YAxis domain={[0, 1]} tick={{ fontSize: 11, fill: '#94a3b8' }} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: '#0f172a',
                          borderColor: '#1e293b',
                          borderRadius: '0.5rem',
                          fontSize: '12px',
                          color: '#f8fafc',
                        }}
                      />
                      <Legend wrapperStyle={{ fontSize: 11 }} />
                      <Bar dataKey="nDCG@10" fill="#4f46e5" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="Recall@50" fill="#10b981" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="MRR" fill="#818cf8" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </div>
            </div>
          )}
        </section>

        {/* Live Human-Judged Evaluation (HumanQrel) */}
        <section className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2 font-heading">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400" /> Live Human Relevance Feedback (Golden QREL Loop)
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Real-time nDCG@10, Recall@50, and MRR computed from recruiter relevance judgments rated inside Shortlist &rarr; Explain.
              </p>
            </div>
            <span className="font-mono text-xs px-2.5 py-1 rounded-full bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 font-semibold">
              {humanEval?.metrics?.total_judgments ?? 0} human judgment(s)
            </span>
          </div>

          {humanEval?.metrics?.available ? (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
              {[
                ['Jobs Evaluated', humanEval.metrics.jobs_evaluated],
                ['Human nDCG@10', humanEval.metrics.ndcg10_mean.toFixed(4)],
                ['Human Recall@50', humanEval.metrics.recall50_mean.toFixed(4)],
                ['Human MRR', humanEval.metrics.mrr_mean.toFixed(4)],
              ].map(([lbl, val]) => (
                <div key={String(lbl)} className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-900/50 p-3">
                  <div className="text-[11px] text-slate-500 dark:text-slate-400">{lbl}</div>
                  <div className="font-mono text-lg font-bold text-slate-900 dark:text-white tabular-nums mt-0.5">{val}</div>
                </div>
              ))}
            </div>
          ) : (
            <div className="text-xs text-slate-500 dark:text-slate-400 rounded-xl border border-dashed border-slate-200 dark:border-slate-800 p-4">
              No human relevance judgments recorded yet. Open any candidate in Shortlist &rarr; Explain and click Ideal / Strong / Poor Match to track real recruiter-verified nDCG.
            </div>
          )}
        </section>
      </div>

      {/* Model Card Modal */}
      {selectedModelId && card && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 backdrop-blur-sm p-4" role="dialog" aria-modal="true">
          <div className="w-full max-w-2xl bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 shadow-2xl overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between bg-slate-50 dark:bg-slate-900">
              <div>
                <h3 className="text-sm font-bold text-slate-900 dark:text-white font-heading">Model Card: {card.id}</h3>
                <p className="text-[11px] text-slate-500 dark:text-slate-400">
                  Task: {card.task} · Licence: {card.licence} · Owner: {card.owner}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setSelectedModelId(null)}
                className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-200 dark:hover:bg-slate-800"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 space-y-3 text-xs max-h-[75vh] overflow-y-auto">
              <div>
                <div className="font-semibold text-slate-700 dark:text-slate-200">Training Data Summary</div>
                <p className="text-slate-600 dark:text-slate-400 mt-0.5">{card.training_data_summary}</p>
              </div>
              <div>
                <div className="font-semibold text-slate-700 dark:text-slate-200">Known Limits</div>
                <ul className="list-disc pl-5 text-slate-600 dark:text-slate-400 mt-0.5 space-y-0.5">
                  {card.known_limits.map((l: string, i: number) => (
                    <li key={i}>{l}</li>
                  ))}
                </ul>
              </div>
              <pre className="whitespace-pre-wrap bg-slate-50 dark:bg-slate-900/70 border border-slate-200 dark:border-slate-800 rounded-xl p-3 text-[11px] text-slate-700 dark:text-slate-300 font-mono">
                {card.markdown}
              </pre>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  )
}
