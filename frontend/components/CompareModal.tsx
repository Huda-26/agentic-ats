'use client'

import { useEffect } from 'react'
import { CheckCircle2, AlertTriangle, XCircle, X } from 'lucide-react'

interface CompareModalProps {
  data: any | null
  onClose: () => void
}

export function CompareModal({ data, onClose }: CompareModalProps) {
  useEffect(() => {
    if (!data) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [data, onClose])

  if (!data) return null
  const cands = data.candidates || []
  const matrix = data.criteria_matrix || []

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 backdrop-blur-sm p-4"
      role="dialog"
      aria-modal="true"
      aria-label="Side-by-side candidate comparison"
    >
      <div className="w-full max-w-5xl bg-white dark:bg-[#111827] rounded-2xl border border-slate-200 dark:border-slate-800 shadow-2xl overflow-hidden max-h-[88vh] flex flex-col">
        <div className="px-6 py-4 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between bg-slate-50 dark:bg-slate-900">
          <div>
            <h2 className="text-base font-bold text-slate-900 dark:text-white font-heading">Side-by-Side Candidate Comparison</h2>
            <p className="font-mono text-xs text-slate-500 dark:text-slate-400">Run {data.run_id} · Job {data.job_id}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close comparison"
            className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-200 dark:hover:bg-slate-800"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-6 overflow-y-auto space-y-5">
          {data.pairwise_summary?.length > 0 && (
            <div className="rounded-xl bg-indigo-50/80 dark:bg-indigo-950/40 border border-indigo-200 dark:border-indigo-800 p-3.5 text-xs text-indigo-950 dark:text-indigo-200 space-y-1">
              <div className="font-bold">Rank Delta Summary</div>
              {data.pairwise_summary.map((line: string, i: number) => (
                <div key={i}>{line}</div>
              ))}
            </div>
          )}

          {/* Subscores Table */}
          <div className="overflow-x-auto border border-slate-200 dark:border-slate-800 rounded-xl">
            <table className="w-full text-left text-xs border-collapse">
              <thead className="bg-slate-50 dark:bg-slate-900/90 border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400">
                <tr>
                  <th className="py-2.5 px-3 font-semibold">Metric</th>
                  {cands.map((c: any) => (
                    <th key={c.resume_id} className="py-2.5 px-3">
                      <div className="font-bold text-slate-900 dark:text-white">#{c.rank} {c.display_name}</div>
                      <div className="font-mono text-[11px] font-normal text-slate-500 dark:text-slate-400">
                        {c.resume_id} · {c.years_experience}y exp
                      </div>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                <tr className="bg-indigo-50/30 dark:bg-indigo-950/20">
                  <td className="py-2.5 px-3 font-semibold text-slate-700 dark:text-slate-200">Overall Score</td>
                  {cands.map((c: any) => (
                    <td key={c.resume_id} className="py-2.5 px-3 font-mono tabular-nums font-bold text-indigo-600 dark:text-indigo-400">
                      {(c.overall_score * 100).toFixed(1)}%
                    </td>
                  ))}
                </tr>
                {[
                  ['Must-Have Coverage', 'must_have_coverage'],
                  ['Experience Fit', 'experience_fit'],
                  ['Semantic Relevance', 'semantic_relevance'],
                  ['Evidence Strength', 'evidence_strength'],
                  ['Nice-to-Have Coverage', 'nice_to_have_coverage'],
                ].map(([label, key]) => (
                  <tr key={key}>
                    <td className="py-2 px-3 text-slate-600 dark:text-slate-300">{label}</td>
                    {cands.map((c: any) => (
                      <td key={c.resume_id} className="py-2 px-3 font-mono tabular-nums text-slate-800 dark:text-slate-200">
                        {((c.subscores?.[key] || 0) * 100).toFixed(0)}%
                      </td>
                    ))}
                  </tr>
                ))}
                <tr>
                  <td className="py-2.5 px-3 font-semibold text-slate-700 dark:text-slate-200">Evidenced Skills</td>
                  {cands.map((c: any) => (
                    <td key={c.resume_id} className="py-2.5 px-3">
                      <div className="flex flex-wrap gap-1">
                        {(c.skills_evidenced || []).slice(0, 8).map((s: string) => (
                          <span
                            key={s}
                            className="px-1.5 py-0.5 rounded bg-emerald-50 dark:bg-emerald-950/60 text-emerald-800 dark:text-emerald-300 text-[10px] font-medium"
                          >
                            {s}
                          </span>
                        ))}
                      </div>
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </div>

          {/* Criteria Status Matrix */}
          <div>
            <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 mb-2">
              Criterion-by-Criterion Status Matrix
            </h3>
            <div className="overflow-x-auto border border-slate-200 dark:border-slate-800 rounded-xl">
              <table className="w-full text-left text-xs border-collapse">
                <thead className="bg-slate-50 dark:bg-slate-900/90 border-b border-slate-200 dark:border-slate-800 text-slate-600 dark:text-slate-400">
                  <tr>
                    <th className="py-2 px-3 font-semibold">Criterion</th>
                    {cands.map((c: any) => (
                      <th key={c.resume_id} className="py-2 px-3 font-semibold text-slate-900 dark:text-white">{c.display_name}</th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                  {matrix.map((row: any) => (
                    <tr key={row.criterion}>
                      <td className="py-2 px-3 font-medium text-slate-800 dark:text-slate-200">{row.criterion}</td>
                      {cands.map((c: any) => {
                        const st = row.statuses[c.resume_id] || 'gap'
                        return (
                          <td key={c.resume_id} className="py-2 px-3">
                            <span
                              className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                                st === 'met'
                                  ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300'
                                  : st === 'partial'
                                  ? 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300'
                                  : 'bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300'
                              }`}
                            >
                              {st === 'met' && <CheckCircle2 className="w-3 h-3" />}
                              {st === 'partial' && <AlertTriangle className="w-3 h-3" />}
                              {st === 'gap' && <XCircle className="w-3 h-3" />}
                              {st}
                            </span>
                          </td>
                        )
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}
