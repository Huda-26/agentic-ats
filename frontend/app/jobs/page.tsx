'use client'

import { Suspense, useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useRouter, useSearchParams } from 'next/navigation'
import { AppShell } from '@/components/AppShell'
import { adviseJobApi, createJobApi, listFairnessAuditsApi, listJobsApi, runFairnessAuditApi, startRankingApi, updateJobApi } from '@/lib/api'
import { Button } from '@/components/ui/button'
import { Briefcase, Play, Plus, Save, Scale, ShieldCheck, Sparkles, X } from 'lucide-react'

function JobsContent() {
  const router = useRouter()
  const searchParams = useSearchParams()
  const urlSelected = searchParams.get('selected')
  const qc = useQueryClient()
  const { data: jobs, isLoading, error } = useQuery({ queryKey: ['jobs'], queryFn: listJobsApi })

  const [selectedId, setSelectedId] = useState<string | null>(urlSelected)
  const [showCreate, setShowCreate] = useState(false)
  const [blindMode, setBlindMode] = useState(false)
  const [advice, setAdvice] = useState<any | null>(null)

  useEffect(() => {
    if (urlSelected) setSelectedId(urlSelected)
  }, [urlSelected])

  // New job form
  const [title, setTitle] = useState('')
  const [company, setCompany] = useState('Work Platform')
  const [location, setLocation] = useState('Remote')
  const [minYears, setMinYears] = useState(2)
  const [mustHaveStr, setMustHaveStr] = useState('Python\nSQL, PostgreSQL')
  const [niceStr, setNiceStr] = useState('Docker, AWS')
  const [rawText, setRawText] = useState('')

  // Edit criteria state
  const selectedJob = (jobs || []).find((j) => j.id === selectedId) || (jobs && jobs[0]) || null
  const [editMinYears, setEditMinYears] = useState<number | null>(null)
  const [editMustHave, setEditMustHave] = useState<string | null>(null)

  const createMut = useMutation({
    mutationFn: () =>
      createJobApi({
        title,
        company,
        location,
        min_years: Number(minYears),
        must_have_groups: mustHaveStr
          .split('\n')
          .map((line) => line.split(',').map((s) => s.trim()).filter(Boolean))
          .filter((g) => g.length > 0),
        nice_to_have: niceStr.split(',').map((s) => s.trim()).filter(Boolean),
        raw_text: rawText || title,
      }),
    onSuccess: (created) => {
      qc.invalidateQueries({ queryKey: ['jobs'] })
      setSelectedId(created.id)
      setShowCreate(false)
      setTitle('')
      setRawText('')
    },
  })

  const updateMut = useMutation({
    mutationFn: () =>
      updateJobApi(selectedJob.id, {
        min_years: editMinYears ?? selectedJob.min_years,
        must_have_groups: (editMustHave ?? selectedJob.must_have_groups.map((g: string[]) => g.join(', ')).join('\n'))
          .split('\n')
          .map((l: string) => l.split(',').map((s: string) => s.trim()).filter(Boolean))
          .filter((g: string[]) => g.length > 0),
      }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['jobs'] })
      setEditMinYears(null)
      setEditMustHave(null)
    },
  })

  const rankMut = useMutation({
    mutationFn: (jobId: string) => startRankingApi(jobId, blindMode, true),
    onSuccess: (res) => {
      router.push(`/shortlist?run=${res.run_id}&job=${res.job_id}`)
    },
  })

  const adviseMut = useMutation({
    mutationFn: (jobId: string) => adviseJobApi(jobId),
    onSuccess: (res) => setAdvice(res),
  })

  const { data: fairnessHistory } = useQuery({
    queryKey: ['fairness-audits', selectedJob?.id],
    queryFn: () => listFairnessAuditsApi(selectedJob.id),
    enabled: Boolean(selectedJob?.id),
  })

  const fairnessMut = useMutation({
    mutationFn: (jobId: string) => runFairnessAuditApi(jobId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['fairness-audits', selectedJob?.id] }),
  })

  return (
    <AppShell>
      <div className="flex flex-wrap items-center justify-between gap-4 mb-5">
        <div>
          <h1 className="text-lg font-bold text-slate-900 dark:text-white font-heading">Jobs &amp; Structured Criteria</h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Configure versioned must-have skill groups, run JDAdvisorAgent audits, and launch the 6-agent ranking pipeline.
          </p>
        </div>
        <Button onClick={() => setShowCreate(!showCreate)} className="text-xs">
          <Plus className="w-4 h-4 mr-1.5" /> New Job Posting
        </Button>
      </div>

      {showCreate && (
        <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 mb-5 space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white font-heading">Create Job Posting</h2>
            <button type="button" onClick={() => setShowCreate(false)} className="p-1 rounded hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-500">
              <X className="w-4 h-4" />
            </button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-4 gap-3">
            <input
              placeholder="Job title (e.g. Backend Python Engineer)"
              value={title}
              onChange={(e) => setTitle(e.target.value)}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 px-3 py-2 text-xs outline-none focus:border-indigo-500"
            />
            <input
              placeholder="Company"
              value={company}
              onChange={(e) => setCompany(e.target.value)}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 px-3 py-2 text-xs outline-none focus:border-indigo-500"
            />
            <input
              placeholder="Location"
              value={location}
              onChange={(e) => setLocation(e.target.value)}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 px-3 py-2 text-xs outline-none focus:border-indigo-500"
            />
            <input
              type="number"
              min={0}
              placeholder="Min years"
              value={minYears}
              onChange={(e) => setMinYears(Number(e.target.value))}
              className="rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 px-3 py-2 text-xs font-mono outline-none focus:border-indigo-500"
            />
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
            <div>
              <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-300 mb-1">
                Must-have groups (one group per line, comma-separated OR alternatives)
              </label>
              <textarea
                rows={3}
                value={mustHaveStr}
                onChange={(e) => setMustHaveStr(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 px-3 py-2 text-xs font-mono outline-none focus:border-indigo-500"
              />
            </div>
            <div>
              <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-300 mb-1">
                Job description text (also extracted by ExtractorAgent)
              </label>
              <textarea
                rows={3}
                value={rawText}
                onChange={(e) => setRawText(e.target.value)}
                placeholder="Paste full job description..."
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 px-3 py-2 text-xs outline-none focus:border-indigo-500"
              />
            </div>
          </div>
          <div className="flex justify-end gap-2">
            <Button variant="outline" size="sm" onClick={() => setShowCreate(false)}>Cancel</Button>
            <Button size="sm" onClick={() => createMut.mutate()} disabled={!title.trim() || createMut.isPending}>
              {createMut.isPending ? 'Saving...' : 'Create Job'}
            </Button>
          </div>
        </div>
      )}

      {isLoading ? (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 animate-pulse">
          <div className="lg:col-span-5 space-y-2.5">
            {[...Array(4)].map((_, i) => (
              <div key={i} className="h-24 bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800" />
            ))}
          </div>
          <div className="lg:col-span-7 h-96 bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800" />
        </div>
      ) : error ? (
        <div role="alert" className="bg-white dark:bg-[#111827] rounded-xl border border-rose-200 dark:border-rose-800 p-6 text-sm text-rose-700 dark:text-rose-300">
          Failed to load jobs.
        </div>
      ) : !jobs?.length ? (
        <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-8 text-center text-sm text-slate-500">
          No jobs yet. Click &ldquo;New Job Posting&rdquo; above to create one.
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          <div className="lg:col-span-5 space-y-2.5">
            {jobs.map((j) => {
              const active = selectedJob?.id === j.id
              return (
                <button
                  key={j.id}
                  type="button"
                  onClick={() => {
                    setSelectedId(j.id)
                    setEditMinYears(null)
                    setEditMustHave(null)
                  }}
                  className={`w-full text-left rounded-xl border p-4 transition-all ${
                    active
                      ? 'bg-white dark:bg-[#111827] border-indigo-500 ring-1 ring-indigo-500/20 shadow-sm'
                      : 'bg-white dark:bg-[#111827] border-slate-200 dark:border-slate-800 hover:border-indigo-300 dark:hover:border-indigo-700'
                  }`}
                >
                  <div className="flex items-center justify-between">
                    <span className="font-mono text-xs font-bold text-indigo-600 dark:text-indigo-400">
                      {j.id} · v{j.version}
                    </span>
                    <span className="text-[11px] px-2 py-0.5 rounded-full bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 font-semibold">
                      {j.status}
                    </span>
                  </div>
                  <div className="text-sm font-semibold text-slate-900 dark:text-white mt-1.5 flex items-center gap-1.5">
                    <Briefcase className="w-4 h-4 text-slate-400 shrink-0" />
                    <span className="truncate">{j.title}</span>
                  </div>
                  <div className="text-xs text-slate-500 dark:text-slate-400 mt-1 flex items-center gap-2">
                    <span>{j.company}</span>
                    <span>·</span>
                    <span>{j.location}</span>
                    <span>·</span>
                    <span className="font-mono tabular-nums">{j.min_years}+ yrs</span>
                  </div>
                </button>
              )
            })}
          </div>

          {selectedJob && (
            <div className="lg:col-span-7 bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-6 space-y-5">
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-slate-100 dark:border-slate-800 pb-4">
                <div>
                  <div className="font-mono text-xs font-semibold text-indigo-600 dark:text-indigo-400">
                    {selectedJob.id} · Version {selectedJob.version}
                  </div>
                  <h2 className="text-lg font-bold text-slate-900 dark:text-white font-heading mt-0.5">{selectedJob.title}</h2>
                  <p className="text-xs text-slate-500 dark:text-slate-400">{selectedJob.company} · {selectedJob.location}</p>
                </div>
                <div className="flex flex-wrap items-center gap-2.5">
                  <label className="flex items-center gap-1.5 text-xs text-slate-700 dark:text-slate-300 cursor-pointer select-none">
                    <input
                      type="checkbox"
                      checked={blindMode}
                      onChange={(e) => setBlindMode(e.target.checked)}
                      className="rounded border-slate-300 dark:border-slate-700 text-indigo-600 focus:ring-indigo-500"
                    />
                    Blind mode (mask PII)
                  </label>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => adviseMut.mutate(selectedJob.id)}
                    disabled={adviseMut.isPending}
                    className="text-xs"
                  >
                    <Sparkles className="w-3.5 h-3.5 mr-1.5 text-indigo-600 dark:text-indigo-400" />
                    {adviseMut.isPending ? 'Analyzing...' : 'AI Criteria Advisor'}
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => fairnessMut.mutate(selectedJob.id)}
                    disabled={fairnessMut.isPending}
                    className="text-xs"
                  >
                    <Scale className="w-3.5 h-3.5 mr-1.5 text-emerald-600 dark:text-emerald-400" />
                    {fairnessMut.isPending ? 'Auditing...' : 'Fairness Audit'}
                  </Button>
                  <Button
                    size="sm"
                    onClick={() => rankMut.mutate(selectedJob.id)}
                    disabled={rankMut.isPending}
                    className="text-xs"
                  >
                    <Play className="w-3.5 h-3.5 mr-1.5" />
                    {rankMut.isPending ? 'Running 6 agents...' : 'Run Ranking Pipeline'}
                  </Button>
                </div>
              </div>

              {advice && advice.job_id === selectedJob.id && (
                <div className="rounded-xl bg-indigo-50/80 dark:bg-indigo-950/40 border border-indigo-200 dark:border-indigo-800 p-4 text-xs space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-bold text-indigo-950 dark:text-indigo-200 flex items-center gap-1.5">
                        <Sparkles className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400" /> JDAdvisorAgent Findings ({advice.model_id_used})
                      </span>
                      {advice.fairness_score !== undefined && (
                        <span
                          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full font-mono text-[10px] font-bold ${
                            advice.verified_fair_badge
                              ? 'bg-emerald-100 dark:bg-emerald-950 text-emerald-800 dark:text-emerald-300'
                              : 'bg-amber-100 dark:bg-amber-950 text-amber-800 dark:text-amber-300'
                          }`}
                        >
                          <ShieldCheck className="w-3 h-3" /> Clarity {advice.fairness_score}/100
                        </span>
                      )}
                    </div>
                    <button
                      type="button"
                      onClick={() => setAdvice(null)}
                      className="text-indigo-700 dark:text-indigo-300 hover:underline font-medium"
                    >
                      Dismiss
                    </button>
                  </div>
                  {(advice.findings || []).map((f: any, idx: number) => (
                    <div key={idx} className="text-slate-700 dark:text-slate-300">
                      <span className="font-mono font-semibold text-indigo-700 dark:text-indigo-300">[{f.category}]</span> {f.message}
                    </div>
                  ))}
                  {advice.suggested_additional_skills?.length > 0 && (
                    <div className="text-slate-600 dark:text-slate-400 pt-1">
                      Suggested normalized skills from text:{' '}
                      <strong className="text-slate-900 dark:text-slate-100">{advice.suggested_additional_skills.join(', ')}</strong>
                    </div>
                  )}
                </div>
              )}

              {fairnessHistory && fairnessHistory.length > 0 && (
                <div className="rounded-xl bg-emerald-50/60 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800 p-4 text-xs space-y-1.5">
                  <div className="flex items-center justify-between">
                    <span className="font-bold text-emerald-900 dark:text-emerald-200 flex items-center gap-1.5">
                      <Scale className="w-3.5 h-3.5" /> Latest Blind vs. Standard Fairness Audit
                    </span>
                    <span className="font-mono text-[11px] font-bold uppercase text-emerald-700 dark:text-emerald-300">
                      {fairnessHistory[0].status} · Top-10 parity {(fairnessHistory[0].top10_overlap * 100).toFixed(0)}%
                    </span>
                  </div>
                  <p className="text-slate-700 dark:text-slate-300">{fairnessHistory[0].summary}</p>
                </div>
              )}

              <div>
                <div className="text-xs font-semibold text-slate-700 dark:text-slate-300 mb-2">
                  Extracted Must-Have Groups (OR within group)
                </div>
                <div className="flex flex-wrap gap-2 mb-3">
                  {selectedJob.must_have_groups.map((grp: string[], idx: number) => (
                    <span
                      key={idx}
                      className="px-2.5 py-1 rounded-lg bg-indigo-50 dark:bg-indigo-950/60 border border-indigo-200 dark:border-indigo-800 text-xs font-medium text-indigo-900 dark:text-indigo-200"
                    >
                      {grp.join(' / ')}
                    </span>
                  ))}
                </div>
                <div className="text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5">Nice-to-have skills</div>
                <div className="flex flex-wrap gap-1.5">
                  {selectedJob.nice_to_have.map((s: string) => (
                    <span
                      key={s}
                      className="px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-xs text-slate-700 dark:text-slate-300"
                    >
                      {s}
                    </span>
                  ))}
                </div>
              </div>

              <div className="bg-slate-50 dark:bg-slate-900/60 rounded-xl p-4 border border-slate-200 dark:border-slate-800">
                <div className="text-xs font-semibold text-slate-700 dark:text-slate-300 mb-2">
                  Edit Criteria (creates new JD version)
                </div>
                <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mb-3">
                  <div>
                    <label className="block text-[11px] text-slate-500 dark:text-slate-400 mb-1">Minimum years</label>
                    <input
                      type="number"
                      min={0}
                      value={editMinYears ?? selectedJob.min_years}
                      onChange={(e) => setEditMinYears(Number(e.target.value))}
                      className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 px-2.5 py-1.5 text-xs font-mono outline-none focus:border-indigo-500"
                    />
                  </div>
                  <div className="md:col-span-2">
                    <label className="block text-[11px] text-slate-500 dark:text-slate-400 mb-1">Must-have groups (one per line)</label>
                    <textarea
                      rows={3}
                      value={editMustHave ?? selectedJob.must_have_groups.map((g: string[]) => g.join(', ')).join('\n')}
                      onChange={(e) => setEditMustHave(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 text-slate-900 dark:text-slate-100 px-2.5 py-1.5 text-xs font-mono outline-none focus:border-indigo-500"
                    />
                  </div>
                </div>
                <Button size="sm" variant="outline" onClick={() => updateMut.mutate()} disabled={updateMut.isPending}>
                  <Save className="w-3.5 h-3.5 mr-1.5" />
                  {updateMut.isPending ? 'Updating...' : 'Save Criteria Version'}
                </Button>
              </div>

              <div>
                <div className="text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5">Raw Job Description</div>
                <pre className="whitespace-pre-wrap text-xs text-slate-600 dark:text-slate-300 bg-slate-50 dark:bg-slate-900/60 rounded-xl p-3.5 border border-slate-200 dark:border-slate-800 max-h-56 overflow-y-auto font-sans">
                  {selectedJob.raw_text}
                </pre>
              </div>
            </div>
          )}
        </div>
      )}
    </AppShell>
  )
}

export default function JobsPage() {
  return (
    <Suspense fallback={<div className="p-8 text-sm text-slate-500">Loading jobs...</div>}>
      <JobsContent />
    </Suspense>
  )
}
