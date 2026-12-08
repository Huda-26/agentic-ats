'use client'

import Link from 'next/link'
import { useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { AppShell } from '@/components/AppShell'
import { getDashboardSummary, startRankingApi } from '@/lib/api'
import { useRouter } from 'next/navigation'
import {
  AlertTriangle,
  ArrowUpRight,
  Briefcase,
  CheckCircle2,
  Clock,
  Cpu,
  FileText,
  Play,
  ShieldAlert,
  Sparkles,
  UserCheck,
  Users,
} from 'lucide-react'

export default function DashboardPage() {
  const router = useRouter()
  const [jobTab, setJobTab] = useState<'ongoing' | 'review'>('ongoing')
  const [runningJobId, setRunningJobId] = useState<string | null>(null)

  const { data, isLoading, error } = useQuery({
    queryKey: ['dashboard-summary'],
    queryFn: getDashboardSummary,
  })

  const handleQuickRank = async (jobId: string) => {
    setRunningJobId(jobId)
    try {
      const res = await startRankingApi(jobId, false, true)
      router.push(`/shortlist?run=${res.run_id}&job=${jobId}`)
    } finally {
      setRunningJobId(null)
    }
  }

  return (
    <AppShell>
      {isLoading ? (
        <div className="space-y-5 animate-pulse">
          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3.5">
            {[...Array(5)].map((_, i) => (
              <div key={i} className="h-24 bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800" />
            ))}
          </div>
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <div className="lg:col-span-8 h-80 bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800" />
            <div className="lg:col-span-4 h-80 bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800" />
          </div>
        </div>
      ) : error || !data ? (
        <div role="alert" className="bg-white dark:bg-[#111827] rounded-xl border border-rose-200 dark:border-rose-800 p-6 text-sm text-rose-700 dark:text-rose-300">
          Failed to load dashboard summary from API. Ensure FastAPI backend is running on port 8000.
        </div>
      ) : (
        <div className="space-y-5">
          {/* Top Pipeline Funnel Strip */}
          <section aria-label="Application pipeline status">
            <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
              <div>
                <h1 className="text-lg font-bold text-slate-900 dark:text-white font-heading">Hiring Command Center</h1>
                <p className="text-xs text-slate-500 dark:text-slate-400">
                  Real-time corpus telemetry, agent throughput, and human-in-the-loop sign-off queue
                </p>
              </div>
              <Link
                href="/shortlist"
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold transition-colors"
              >
                <Sparkles className="w-3.5 h-3.5" /> Open Shortlist
              </Link>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3.5">
              {[
                { label: 'Talent Pool', val: data.pipeline_tiles.total_resumes, icon: FileText, tint: 'text-indigo-600 bg-indigo-50 dark:bg-indigo-950/50 dark:text-indigo-400', href: '/upload' },
                { label: 'Shortlisted', val: data.pipeline_tiles.shortlisted, icon: UserCheck, tint: 'text-emerald-600 bg-emerald-50 dark:bg-emerald-950/50 dark:text-emerald-400', href: '/shortlist' },
                { label: 'Rec. Reject', val: data.pipeline_tiles.recommended_reject, icon: Users, tint: 'text-slate-600 bg-slate-100 dark:bg-slate-800 dark:text-slate-300', href: '/shortlist' },
                { label: 'Awaiting Sign-Off', val: data.pipeline_tiles.pending_approvals, icon: Clock, tint: 'text-amber-600 bg-amber-50 dark:bg-amber-950/50 dark:text-amber-400', href: '/approvals' },
                { label: 'Human Decided', val: data.pipeline_tiles.decided_approvals, icon: CheckCircle2, tint: 'text-emerald-700 bg-emerald-50 dark:bg-emerald-950/50 dark:text-emerald-400', href: '/approvals' },
              ].map((tile) => {
                const Icon = tile.icon
                return (
                  <Link
                    key={tile.label}
                    href={tile.href}
                    className="group bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-4 hover:border-indigo-300 dark:hover:border-indigo-700 transition-colors"
                  >
                    <div className="flex items-center justify-between mb-2">
                      <span className={`w-8 h-8 rounded-lg flex items-center justify-center ${tile.tint}`}>
                        <Icon className="w-4 h-4" />
                      </span>
                      <ArrowUpRight className="w-3.5 h-3.5 text-slate-300 group-hover:text-indigo-500 transition-colors" />
                    </div>
                    <div className="font-mono text-2xl font-bold text-slate-900 dark:text-white tabular-nums">
                      {tile.val}
                    </div>
                    <div className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">{tile.label}</div>
                  </Link>
                )
              })}
            </div>
          </section>

          {/* Main Grid */}
          <div className="grid grid-cols-1 xl:grid-cols-12 gap-5">
            {/* Left 3 cols: Compliance & Security Signals */}
            <section className="xl:col-span-3 space-y-3">
              <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-3">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Agent Safety &amp; Queue</h2>
                  <p className="text-[11px] text-slate-500 dark:text-slate-400">Quarantined threats &amp; HITL gates</p>
                </div>

                <Link
                  href="/approvals"
                  className="flex items-center justify-between rounded-xl border border-amber-200/80 dark:border-amber-900/60 bg-amber-50/60 dark:bg-amber-950/20 p-3 hover:border-amber-300 transition-colors"
                >
                  <div className="flex items-center gap-2.5">
                    <Clock className="w-4 h-4 text-amber-600" />
                    <span className="text-xs font-medium text-slate-800 dark:text-slate-200">Pending Approvals</span>
                  </div>
                  <span className="font-mono text-sm font-bold text-amber-700 dark:text-amber-300">
                    {data.pipeline_tiles.pending_approvals}
                  </span>
                </Link>

                <Link
                  href="/jobs"
                  className="flex items-center justify-between rounded-xl border border-indigo-200/70 dark:border-indigo-900/60 bg-indigo-50/50 dark:bg-indigo-950/20 p-3 hover:border-indigo-300 transition-colors"
                >
                  <div className="flex items-center gap-2.5">
                    <Briefcase className="w-4 h-4 text-indigo-600 dark:text-indigo-400" />
                    <span className="text-xs font-medium text-slate-800 dark:text-slate-200">Active Job Roles</span>
                  </div>
                  <span className="font-mono text-sm font-bold text-indigo-700 dark:text-indigo-300">
                    {data.total_jobs}
                  </span>
                </Link>

                <Link
                  href="/upload"
                  className="flex items-center justify-between rounded-xl border border-rose-200/80 dark:border-rose-900/60 bg-rose-50/60 dark:bg-rose-950/20 p-3 hover:border-rose-300 transition-colors"
                >
                  <div className="flex items-center gap-2.5">
                    <ShieldAlert className="w-4 h-4 text-rose-600" />
                    <span className="text-xs font-medium text-slate-800 dark:text-slate-200">Quarantined Injections</span>
                  </div>
                  <span className="font-mono text-sm font-bold text-rose-700 dark:text-rose-300">
                    {data.quality_flags.quarantined_injections}
                  </span>
                </Link>

                <Link
                  href="/upload"
                  className="flex items-center justify-between rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-800/40 p-3 hover:border-slate-300 transition-colors"
                >
                  <div className="flex items-center gap-2.5">
                    <AlertTriangle className="w-4 h-4 text-amber-500" />
                    <span className="text-xs font-medium text-slate-800 dark:text-slate-200">Keyword Stuffers</span>
                  </div>
                  <span className="font-mono text-sm font-bold text-slate-800 dark:text-slate-200">
                    {data.quality_flags.keyword_stuffed}
                  </span>
                </Link>
              </div>
            </section>

            {/* Center 5 cols: Jobs Overview */}
            <section className="xl:col-span-5 bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5">
              <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
                <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Active Pipelines</h2>
                <div className="inline-flex rounded-lg border border-slate-200 dark:border-slate-700 p-0.5 text-[11px]">
                  <button
                    type="button"
                    onClick={() => setJobTab('ongoing')}
                    className={`px-2.5 py-1 rounded-md font-semibold transition-colors ${
                      jobTab === 'ongoing'
                        ? 'bg-indigo-600 text-white'
                        : 'text-slate-600 dark:text-slate-400'
                    }`}
                  >
                    Ongoing
                  </button>
                  <button
                    type="button"
                    onClick={() => setJobTab('review')}
                    className={`px-2.5 py-1 rounded-md font-semibold transition-colors ${
                      jobTab === 'review'
                        ? 'bg-indigo-600 text-white'
                        : 'text-slate-600 dark:text-slate-400'
                    }`}
                  >
                    Review
                  </button>
                </div>
              </div>

              <div className="overflow-x-auto">
                <table className="w-full text-left border-collapse text-xs">
                  <thead>
                    <tr className="border-b border-slate-200 dark:border-slate-800 text-[11px] text-slate-400 font-medium">
                      <th className="py-2 pr-2">Role</th>
                      <th className="py-2 px-2">Status</th>
                      <th className="py-2 px-2">Min</th>
                      <th className="py-2 pl-2 text-right">Run</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                    {data.jobs
                      .filter((j: any) => (jobTab === 'ongoing' ? j.status === 'ongoing' : j.status !== 'ongoing'))
                      .map((j: any) => (
                        <tr key={j.id} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/30">
                          <td className="py-2.5 pr-2">
                            <Link href={`/jobs?selected=${j.id}`} className="font-semibold text-slate-800 dark:text-slate-100 hover:text-indigo-600">
                              {j.title}
                            </Link>
                            <div className="text-[11px] text-slate-400">{j.company} · {j.location}</div>
                          </td>
                          <td className="py-2.5 px-2">
                            <span
                              className={`inline-block px-2 py-0.5 rounded-full text-[10px] font-semibold ${
                                j.status === 'ongoing'
                                  ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300'
                                  : 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300'
                              }`}
                            >
                              {j.status === 'ongoing' ? 'Active' : 'Review'}
                            </span>
                          </td>
                          <td className="py-2.5 px-2 font-mono text-slate-600 dark:text-slate-300">{j.min_years}y+</td>
                          <td className="py-2.5 pl-2 text-right">
                            <button
                              type="button"
                              disabled={runningJobId === j.id}
                              onClick={() => handleQuickRank(j.id)}
                              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 hover:bg-indigo-600 hover:text-white text-[11px] font-semibold transition-colors disabled:opacity-50"
                            >
                              <Play className="w-3 h-3" />
                              {runningJobId === j.id ? '...' : 'Rank'}
                            </button>
                          </td>
                        </tr>
                      ))}
                  </tbody>
                </table>
              </div>
            </section>

            {/* Right 4 cols: Recent Agent Runs & Model Registry Health */}
            <section className="xl:col-span-4 bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4">
              <div className="flex items-center justify-between">
                <div>
                  <h2 className="text-sm font-semibold text-slate-900 dark:text-white">Agent Activity Feed</h2>
                  <p className="text-[11px] text-slate-400">OCR scans processed: {data.quality_flags.scanned_resumes}</p>
                </div>
                <Link href="/shortlist" className="text-xs font-semibold text-indigo-600 dark:text-indigo-400 hover:underline">
                  All runs
                </Link>
              </div>

              <div className="space-y-2">
                {data.recent_runs.slice(0, 4).map((run: any) => (
                  <Link
                    key={run.id}
                    href={`/shortlist?run=${run.id}&job=${run.job_id}`}
                    className="flex items-center justify-between rounded-xl border border-slate-200 dark:border-slate-800 p-3 hover:border-indigo-300 dark:hover:border-indigo-700 transition-colors"
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <span className="font-mono text-[11px] font-bold px-2 py-1 rounded-lg bg-indigo-50 dark:bg-indigo-950 text-indigo-700 dark:text-indigo-300 shrink-0">
                        {run.job_id}
                      </span>
                      <div className="min-w-0">
                        <div className="font-mono text-xs font-semibold text-slate-800 dark:text-slate-100 truncate">{run.id}</div>
                        <div className="text-[11px] text-slate-400">
                          {run.blind_mode ? 'Blind' : 'Standard'} · <span className="text-emerald-600 dark:text-emerald-400 font-medium">{run.status}</span>
                        </div>
                      </div>
                    </div>
                    <ArrowUpRight className="w-4 h-4 text-slate-400 shrink-0" />
                  </Link>
                ))}
              </div>

              <div className="pt-3 border-t border-slate-100 dark:border-slate-800">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs font-semibold text-slate-700 dark:text-slate-300 flex items-center gap-1.5">
                    <Cpu className="w-3.5 h-3.5 text-indigo-500" /> Registered Models
                  </span>
                  <Link href="/models" className="text-[11px] text-indigo-600 dark:text-indigo-400 hover:underline">
                    Cards &amp; Eval
                  </Link>
                </div>
                <div className="space-y-1.5">
                  {data.models_health.slice(0, 4).map((m: any) => (
                    <div key={m.id} className="flex items-center justify-between text-[11px]">
                      <span className="font-mono text-slate-600 dark:text-slate-400 truncate max-w-[190px]">{m.id}</span>
                      <span
                        className={`px-1.5 py-0.5 rounded font-semibold ${
                          m.status === 'available'
                            ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300'
                            : m.status === 'fallback_active'
                            ? 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300'
                            : 'bg-slate-100 dark:bg-slate-800 text-slate-500'
                        }`}
                      >
                        {m.status}
                      </span>
                    </div>
                  ))}
                </div>
                {data.stack && (
                  <div className="mt-3 pt-2.5 border-t border-slate-100 dark:border-slate-800 flex flex-wrap gap-1.5">
                    {[
                      'React.js',
                      'FastAPI',
                      data.stack.database_details?.is_postgres ? 'PostgreSQL' : 'PostgreSQL/SQLite',
                      'FAISS',
                      'LangGraph',
                      'Hugging Face',
                    ].map((badge) => (
                      <span
                        key={badge}
                        className="font-mono text-[10px] px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300"
                      >
                        {badge}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </section>
          </div>
        </div>
      )}
    </AppShell>
  )
}
