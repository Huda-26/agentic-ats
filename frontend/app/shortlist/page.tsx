'use client'

import { Suspense, useEffect, useState } from 'react'
import { useSearchParams } from 'next/navigation'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AppShell } from '@/components/AppShell'
import { AgentPipelineStepper } from '@/components/AgentPipelineStepper'
import { CompareModal } from '@/components/CompareModal'
import { ExplanationDrawer } from '@/components/ExplanationDrawer'
import {
  compareCandidatesApi,
  getRankingDetailApi,
  getRunEventsUrl,
  getRunTraceApi,
  listJobsApi,
  listRankingsApi,
  movePipelineStageApi,
  proposeApprovalApi,
  simulateRankingApi,
  startRankingApi,
} from '@/lib/api'
import { Button } from '@/components/ui/button'
import {
  Activity,
  AlertTriangle,
  Download,
  Eye,
  GitCompare,
  Kanban,
  Play,
  ScanLine,
  ShieldAlert,
  Sliders,
  ThumbsDown,
  X,
} from 'lucide-react'

function ShortlistContent() {
  const qc = useQueryClient()
  const searchParams = useSearchParams()
  const urlRun = searchParams.get('run')
  const urlJob = searchParams.get('job')

  const [selectedJobId, setSelectedJobId] = useState<string>(urlJob || 'J01')
  const [selectedRunId, setSelectedRunId] = useState<string | null>(urlRun)
  const [blindMode, setBlindMode] = useState(false)
  const [drawerCandidateIdx, setDrawerCandidateIdx] = useState<number | null>(null)
  const [showTrace, setShowTrace] = useState(false)
  const [proposeTarget, setProposeTarget] = useState<any | null>(null)
  const [proposeReason, setProposeReason] = useState('Missing required must-have criteria')
  const [actionMsg, setActionMsg] = useState<string | null>(null)
  const [selectedForCompare, setSelectedForCompare] = useState<string[]>([])
  const [compareData, setCompareData] = useState<any | null>(null)
  const [liveSteps, setLiveSteps] = useState<any[]>([])
  const [streamingRunId, setStreamingRunId] = useState<string | null>(null)
  const [showSimulator, setShowSimulator] = useState(false)
  const [simMustWeight, setSimMustWeight] = useState(0.4)
  const [simExpWeight, setSimExpWeight] = useState(0.2)
  const [simSemWeight, setSimSemWeight] = useState(0.2)
  const [simMinYears, setSimMinYears] = useState<string>('')
  const [simResult, setSimResult] = useState<any | null>(null)

  const { data: jobs } = useQuery({ queryKey: ['jobs'], queryFn: listJobsApi })
  const { data: runs } = useQuery({
    queryKey: ['rankings', selectedJobId],
    queryFn: () => listRankingsApi(selectedJobId),
  })

  useEffect(() => {
    if (urlRun) {
      setSelectedRunId(urlRun)
    } else if (runs && runs.length > 0 && (!selectedRunId || !runs.some((r) => r.id === selectedRunId))) {
      setSelectedRunId(runs[0].id)
    }
  }, [runs, urlRun, selectedRunId])

  const { data: detail, isLoading } = useQuery({
    queryKey: ['ranking-detail', selectedRunId],
    queryFn: () => getRankingDetailApi(selectedRunId!),
    enabled: Boolean(selectedRunId),
  })

  const { data: trace, isLoading: traceLoading } = useQuery({
    queryKey: ['run-trace', selectedRunId],
    queryFn: () => getRunTraceApi(selectedRunId!),
    enabled: Boolean(selectedRunId) && showTrace,
  })

  const runMut = useMutation({
    mutationFn: () => startRankingApi(selectedJobId, blindMode, false),
    onSuccess: (res) => {
      setLiveSteps([])
      setStreamingRunId(res.run_id)
      const es = new EventSource(getRunEventsUrl(res.run_id))
      es.addEventListener('step', (ev: any) => {
        try {
          const step = JSON.parse(ev.data)
          setLiveSteps((prev) => [...prev, step])
        } catch {}
      })
      es.addEventListener('done', () => {
        es.close()
        setStreamingRunId(null)
        setSelectedRunId(res.run_id)
        qc.invalidateQueries({ queryKey: ['rankings'] })
        qc.invalidateQueries({ queryKey: ['ranking-detail', res.run_id] })
        qc.invalidateQueries({ queryKey: ['dashboard-summary'] })
      })
      es.onerror = () => {
        es.close()
        setStreamingRunId(null)
        setSelectedRunId(res.run_id)
      }
    },
  })

  const compareMut = useMutation({
    mutationFn: () => compareCandidatesApi(selectedRunId!, selectedForCompare),
    onSuccess: (res) => setCompareData(res),
  })

  const proposeMut = useMutation({
    mutationFn: (payload: { cand: any; action: 'reject' | 'offer'; reason: string }) =>
      proposeApprovalApi({
        run_id: selectedRunId!,
        job_id: detail.run.job_id,
        resume_id: payload.cand.resume_id,
        proposed_action: payload.action,
        reason: payload.reason,
      }),
    onSuccess: (_res, vars) => {
      setProposeTarget(null)
      setActionMsg(`Proposed ${vars.action} for ${vars.cand.display_name} — sent to Approvals queue for human sign-off.`)
      qc.invalidateQueries({ queryKey: ['ranking-detail', selectedRunId] })
      qc.invalidateQueries({ queryKey: ['approvals'] })
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] })
    },
  })

  const simMut = useMutation({
    mutationFn: () =>
      simulateRankingApi(selectedRunId!, {
        weights_override: {
          must_have_coverage: simMustWeight,
          experience_fit: simExpWeight,
          semantic_relevance: simSemWeight,
        },
        min_years_override: simMinYears.trim() !== '' ? Number(simMinYears) : undefined,
      }),
    onSuccess: (res) => setSimResult(res),
  })

  const pipelineMut = useMutation({
    mutationFn: (cand: any) =>
      movePipelineStageApi({
        job_id: detail.run.job_id,
        resume_id: cand.resume_id,
        run_id: selectedRunId,
        stage: 'screened',
        notes: `Moved from shortlist rank #${cand.rank} (${(cand.overall_score * 100).toFixed(1)}%)`,
      }),
    onSuccess: (_res, cand) => {
      setActionMsg(`Added ${cand.display_name} to Pipeline Board (Screened stage).`)
      qc.invalidateQueries({ queryKey: ['pipeline'] })
    },
  })

  const candidates = detail?.candidates || []
  const drawerCand = drawerCandidateIdx !== null ? candidates[drawerCandidateIdx] : null
  const nextCand = drawerCandidateIdx !== null ? candidates[drawerCandidateIdx + 1] : null

  const exportCsv = () => {
    if (!candidates.length) return
    const header = 'rank,resume_id,name,overall_score,must_have_coverage,experience_fit,semantic_relevance,decision_status\n'
    const rows = candidates
      .map(
        (c: any) =>
          `${c.rank},${c.resume_id},"${c.display_name}",${c.overall_score},${c.subscores.must_have_coverage},${c.subscores.experience_fit},${c.subscores.semantic_relevance},${c.decision_status}`
      )
      .join('\n')
    const blob = new Blob([header + rows], { type: 'text/csv' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `shortlist_${selectedJobId}_${selectedRunId}.csv`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <AppShell>
      {/* Page Title */}
      <div className="mb-4">
        <h1 className="text-lg font-bold text-slate-900 dark:text-white font-heading">Candidate Shortlist &amp; Agent Copilot</h1>
        <p className="text-xs text-slate-500 dark:text-slate-400">
          Inspect decomposed match subscores, compare candidates side-by-side, verify span evidence, and queue human approvals.
        </p>
      </div>

      {/* Controls bar */}
      <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-4 mb-5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap items-center gap-3 w-full lg:w-auto">
          <div className="w-full sm:w-auto min-w-0">
            <label htmlFor="job-select" className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-0.5">Job</label>
            <select
              id="job-select"
              value={selectedJobId}
              onChange={(e) => {
                setSelectedJobId(e.target.value)
                setSelectedRunId(null)
                setSelectedForCompare([])
              }}
              className="w-full sm:w-auto max-w-full rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 outline-none focus:border-indigo-500"
            >
              {(jobs || []).map((j) => (
                <option key={j.id} value={j.id}>
                  {j.id} — {j.title}
                </option>
              ))}
            </select>
          </div>

          <div className="w-full sm:w-auto min-w-0">
            <label htmlFor="run-select" className="block text-[11px] font-semibold text-slate-500 dark:text-slate-400 mb-0.5">Ranking Run</label>
            <select
              id="run-select"
              value={selectedRunId || ''}
              onChange={(e) => {
                setSelectedRunId(e.target.value)
                setSelectedForCompare([])
              }}
              className="w-full sm:w-auto max-w-full rounded-lg border border-slate-300 dark:border-slate-700 px-3 py-1.5 text-xs font-mono bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 outline-none focus:border-indigo-500"
            >
              {(runs || []).map((r) => (
                <option key={r.id} value={r.id}>
                  {r.id} ({r.status}{r.blind_mode ? ', blind' : ''})
                </option>
              ))}
            </select>
          </div>

          <label className="flex items-center gap-1.5 text-xs text-slate-700 dark:text-slate-300 mt-4 cursor-pointer select-none">
            <input
              type="checkbox"
              checked={blindMode}
              onChange={(e) => setBlindMode(e.target.checked)}
              className="rounded border-slate-300 dark:border-slate-700 text-indigo-600 focus:ring-indigo-500"
            />
            Blind mode
          </label>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {selectedRunId && (
            <>
              <Button
                variant="outline"
                size="sm"
                onClick={() => compareMut.mutate()}
                disabled={selectedForCompare.length < 2 || compareMut.isPending}
                className="text-xs"
              >
                <GitCompare className="w-3.5 h-3.5 mr-1.5 text-indigo-600 dark:text-indigo-400" />
                Compare ({selectedForCompare.length})
              </Button>
              <Button variant="outline" size="sm" onClick={() => setShowSimulator(!showSimulator)} className="text-xs">
                <Sliders className="w-3.5 h-3.5 mr-1.5 text-indigo-600 dark:text-indigo-400" /> What-If Simulator
              </Button>
              <Button variant="outline" size="sm" onClick={() => setShowTrace(true)} className="text-xs">
                <Activity className="w-3.5 h-3.5 mr-1.5 text-emerald-600 dark:text-emerald-400" /> Agent Trace
              </Button>
              <Button variant="outline" size="sm" onClick={exportCsv} disabled={!candidates.length} className="text-xs">
                <Download className="w-3.5 h-3.5 mr-1.5" /> Export CSV
              </Button>
            </>
          )}
          <Button
            size="sm"
            onClick={() => runMut.mutate()}
            disabled={runMut.isPending || Boolean(streamingRunId)}
            className="text-xs"
          >
            <Play className="w-3.5 h-3.5 mr-1.5" />
            {streamingRunId ? 'Streaming 6 agents...' : runMut.isPending ? 'Starting...' : 'Run New Ranking'}
          </Button>
        </div>
      </div>

      {/* Live 6-Agent Visual Pipeline Stream */}
      {streamingRunId && (
        <div className="mb-5 rounded-xl bg-white dark:bg-[#111827] border border-indigo-200 dark:border-indigo-800 p-4 space-y-3">
          <div className="flex items-center justify-between">
            <div className="text-xs font-bold text-slate-900 dark:text-white flex items-center gap-2">
              <span className="w-2 h-2 rounded-full bg-indigo-600 animate-ping" />
              Live 6-Agent Pipeline Execution (<span className="font-mono text-indigo-600 dark:text-indigo-400">{streamingRunId}</span>)
            </div>
            <span className="font-mono text-[11px] text-slate-400">{liveSteps.length}/6 agents complete</span>
          </div>
          <AgentPipelineStepper steps={liveSteps} streaming />
        </div>
      )}

      {showSimulator && selectedRunId && (
        <div className="mb-5 rounded-xl bg-white dark:bg-[#111827] border border-indigo-200 dark:border-indigo-800 p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2 font-heading">
                <Sliders className="w-4 h-4 text-indigo-600 dark:text-indigo-400" /> Interactive What-If Scoring &amp; Gate Simulator
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Preview live rank shifts under adjusted rubric weights or relaxed years minimum without mutating stored run telemetry.
              </p>
            </div>
            <Button size="sm" onClick={() => simMut.mutate()} disabled={simMut.isPending} className="text-xs">
              {simMut.isPending ? 'Simulating...' : 'Run What-If Preview'}
            </Button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3 text-xs">
            <label className="block">
              <span className="text-slate-600 dark:text-slate-300 font-medium">Must-Have Weight ({simMustWeight})</span>
              <input
                type="range"
                min={0.1}
                max={0.7}
                step={0.05}
                value={simMustWeight}
                onChange={(e) => setSimMustWeight(Number(e.target.value))}
                className="w-full mt-1 accent-indigo-600"
              />
            </label>
            <label className="block">
              <span className="text-slate-600 dark:text-slate-300 font-medium">Experience Weight ({simExpWeight})</span>
              <input
                type="range"
                min={0.05}
                max={0.5}
                step={0.05}
                value={simExpWeight}
                onChange={(e) => setSimExpWeight(Number(e.target.value))}
                className="w-full mt-1 accent-indigo-600"
              />
            </label>
            <label className="block">
              <span className="text-slate-600 dark:text-slate-300 font-medium">Semantic Weight ({simSemWeight})</span>
              <input
                type="range"
                min={0.05}
                max={0.5}
                step={0.05}
                value={simSemWeight}
                onChange={(e) => setSimSemWeight(Number(e.target.value))}
                className="w-full mt-1 accent-indigo-600"
              />
            </label>
            <label className="block">
              <span className="text-slate-600 dark:text-slate-300 font-medium">Override Min Years</span>
              <input
                type="number"
                min={0}
                placeholder="Keep default"
                value={simMinYears}
                onChange={(e) => setSimMinYears(e.target.value)}
                className="w-full mt-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-2.5 py-1 text-xs font-mono"
              />
            </label>
          </div>

          {simResult && (
            <div className="border-t border-slate-100 dark:border-slate-800 pt-3 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-slate-500 border-b border-slate-200 dark:border-slate-800">
                  <tr>
                    <th className="py-1.5 px-2">New Rank</th>
                    <th className="py-1.5 px-2">Candidate</th>
                    <th className="py-1.5 px-2">Rank Delta</th>
                    <th className="py-1.5 px-2">Simulated Score</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                  {(simResult.candidates || []).slice(0, 6).map((sc: any) => (
                    <tr key={sc.resume_id}>
                      <td className="py-1.5 px-2 font-mono font-bold">#{sc.new_rank}</td>
                      <td className="py-1.5 px-2">{sc.display_name}</td>
                      <td className="py-1.5 px-2 font-mono">
                        <span className={sc.rank_delta > 0 ? 'text-emerald-600' : sc.rank_delta < 0 ? 'text-rose-600' : 'text-slate-400'}>
                          {sc.rank_delta > 0 ? `+${sc.rank_delta}` : sc.rank_delta}
                        </span>
                      </td>
                      <td className="py-1.5 px-2 font-mono text-indigo-600 dark:text-indigo-400">
                        {(sc.new_score * 100).toFixed(1)}% ({sc.score_delta_pct >= 0 ? `+${sc.score_delta_pct}` : sc.score_delta_pct}%)
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      )}

      {actionMsg && (
        <div className="mb-4 rounded-xl bg-indigo-50 dark:bg-indigo-950/40 border border-indigo-200 dark:border-indigo-800 text-indigo-950 dark:text-indigo-200 text-xs px-4 py-3 flex items-center justify-between">
          <span>{actionMsg}</span>
          <button type="button" onClick={() => setActionMsg(null)} className="text-indigo-700 dark:text-indigo-300 hover:underline font-semibold">
            Dismiss
          </button>
        </div>
      )}

      {/* Ranked Table */}
      {isLoading ? (
        <div className="space-y-2 animate-pulse bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5">
          {[...Array(6)].map((_, i) => (
            <div key={i} className="h-12 bg-slate-100 dark:bg-slate-800 rounded-lg" />
          ))}
        </div>
      ) : !selectedRunId || candidates.length === 0 ? (
        <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-10 text-center text-sm text-slate-500">
          No ranking run found for {selectedJobId}. Click &ldquo;Run New Ranking&rdquo; above to execute the 6-agent pipeline.
        </div>
      ) : (
        <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden">
          <div className="px-5 py-3 border-b border-slate-100 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2 text-xs text-slate-500 dark:text-slate-400">
            <span>
              Top-<span className="font-mono font-semibold">{candidates.length}</span> reranked · Models:{' '}
              <span className="font-mono font-medium text-slate-700 dark:text-slate-200">
                {detail.run.model_ids_used.join(', ')}
              </span>
            </span>
            <span className="font-mono text-[11px]">
              Config: {detail.run.scoring_config_version} · Index: {detail.run.index_version}
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs border-collapse">
              <thead className="bg-slate-50 dark:bg-slate-900/80 border-b border-slate-200 dark:border-slate-800 text-slate-500 dark:text-slate-400">
                <tr>
                  <th className="py-2.5 px-3 w-8 font-semibold">Cmp</th>
                  <th className="py-2.5 px-3 font-semibold">Rank</th>
                  <th className="py-2.5 px-3 font-semibold">Candidate</th>
                  <th className="py-2.5 px-3 font-semibold">Score</th>
                  <th className="py-2.5 px-3 font-semibold">Subscores (Must / Exp / Sem / Evid)</th>
                  <th className="py-2.5 px-3 font-semibold">Must-Have Gaps &amp; Flags</th>
                  <th className="py-2.5 px-3 font-semibold">Decision Status</th>
                  <th className="py-2.5 px-3 text-right font-semibold">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                {candidates.map((c: any, idx: number) => {
                  const checked = selectedForCompare.includes(c.resume_id)
                  return (
                    <tr
                      key={c.resume_id}
                      className={`transition-colors hover:bg-indigo-50/40 dark:hover:bg-indigo-950/25 ${
                        checked ? 'bg-indigo-50/60 dark:bg-indigo-950/35' : ''
                      }`}
                    >
                      <td className="py-3 px-3">
                        <input
                          type="checkbox"
                          aria-label={`Select ${c.display_name} for comparison`}
                          checked={checked}
                          onChange={(e) => {
                            if (e.target.checked && selectedForCompare.length < 4) {
                              setSelectedForCompare([...selectedForCompare, c.resume_id])
                            } else if (!e.target.checked) {
                              setSelectedForCompare(selectedForCompare.filter((id) => id !== c.resume_id))
                            }
                          }}
                          className="rounded border-slate-300 dark:border-slate-700 text-indigo-600 focus:ring-indigo-500"
                        />
                      </td>
                      <td className="py-3 px-3 font-mono font-bold text-slate-700 dark:text-slate-200 tabular-nums">
                        #{c.rank}
                      </td>
                      <td className="py-3 px-3">
                        <div className="font-semibold text-slate-900 dark:text-white">{c.display_name}</div>
                        <div className="font-mono text-[11px] text-slate-400">
                          {c.resume_id} · {c.years_experience} yrs exp
                        </div>
                      </td>
                      <td className="py-3 px-3">
                        <span className="font-mono tabular-nums text-sm font-bold text-indigo-600 dark:text-indigo-400">
                          {(c.overall_score * 100).toFixed(1)}%
                        </span>
                      </td>
                      <td className="py-3 px-3">
                        <div className="flex items-center gap-1.5">
                          {[
                            ['M', c.subscores.must_have_coverage, 'bg-indigo-600'],
                            ['E', c.subscores.experience_fit, 'bg-emerald-500'],
                            ['S', c.subscores.semantic_relevance, 'bg-violet-500'],
                            ['Ev', c.subscores.evidence_strength, 'bg-teal-500'],
                          ].map(([lbl, val, cls]: any) => (
                            <div key={lbl} title={`${lbl}: ${(val * 100).toFixed(0)}%`} className="w-11">
                              <div className="font-mono text-[10px] text-slate-400 flex justify-between tabular-nums">
                                <span>{lbl}</span>
                                <span>{Math.round(val * 100)}</span>
                              </div>
                              <div className="h-1.5 bg-slate-100 dark:bg-slate-800 rounded-full overflow-hidden">
                                <div className={`h-full ${cls}`} style={{ width: `${Math.round(val * 100)}%` }} />
                              </div>
                            </div>
                          ))}
                        </div>
                      </td>
                      <td className="py-3 px-3 max-w-xs">
                        <div className="flex flex-wrap gap-1">
                          {c.must_have_gaps.map((g: string) => (
                            <span
                              key={g}
                              className="px-1.5 py-0.5 rounded bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300 text-[10px] font-medium"
                            >
                              Gap: {g}
                            </span>
                          ))}
                          {c.flags?.has_injection && (
                            <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-rose-100 dark:bg-rose-950 text-rose-800 dark:text-rose-300 text-[10px] font-bold">
                              <ShieldAlert className="w-3 h-3" /> Injection
                            </span>
                          )}
                          {c.flags?.keyword_stuffed && (
                            <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-amber-100 dark:bg-amber-950 text-amber-800 dark:text-amber-300 text-[10px] font-bold">
                              <AlertTriangle className="w-3 h-3" /> Stuffed
                            </span>
                          )}
                          {c.flags?.is_scanned && (
                            <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 text-[10px]">
                              <ScanLine className="w-3 h-3" /> OCR
                            </span>
                          )}
                          {!c.must_have_gaps.length && !c.flags?.has_injection && !c.flags?.keyword_stuffed && (
                            <span className="text-emerald-700 dark:text-emerald-400 text-[11px] font-medium">All must-haves met</span>
                          )}
                        </div>
                      </td>
                      <td className="py-3 px-3">
                        <span
                          className={`px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                            c.decision_status === 'shortlisted'
                              ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300'
                              : c.decision_status === 'pending_approval'
                              ? 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300'
                              : c.decision_status === 'approved_reject'
                              ? 'bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300'
                              : 'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300'
                          }`}
                        >
                          {c.decision_status}
                        </span>
                      </td>
                      <td className="py-3 px-3 text-right whitespace-nowrap space-x-1.5">
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => setDrawerCandidateIdx(idx)}
                          className="text-xs h-7 px-2.5"
                        >
                          <Eye className="w-3.5 h-3.5 mr-1 text-indigo-600 dark:text-indigo-400" /> Explain
                        </Button>
                        <Button
                          size="sm"
                          variant="outline"
                          onClick={() => pipelineMut.mutate(c)}
                          disabled={pipelineMut.isPending}
                          className="text-xs h-7 px-2"
                        >
                          <Kanban className="w-3 h-3 mr-1 text-emerald-600 dark:text-emerald-400" /> Pipeline
                        </Button>
                        {(c.decision_status === 'shortlisted' || c.decision_status === 'recommended_reject') && (
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => {
                              setProposeTarget(c)
                              setProposeReason(
                                c.must_have_gaps.length
                                  ? `Missing must-have criteria: ${c.must_have_gaps.join(', ')}`
                                  : 'Recruiter review recommends rejection'
                              )
                            }}
                            className="text-xs h-7 px-2.5 text-rose-600 dark:text-rose-400 border-rose-200 dark:border-rose-800 hover:bg-rose-50 dark:hover:bg-rose-950/40"
                          >
                            <ThumbsDown className="w-3 h-3 mr-1" /> Propose Reject
                          </Button>
                        )}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Propose Reject Modal */}
      {proposeTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 backdrop-blur-sm p-4" role="dialog" aria-modal="true">
          <div className="w-full max-w-md bg-white dark:bg-[#111827] rounded-2xl border border-slate-200 dark:border-slate-800 p-6 shadow-2xl space-y-4">
            <h3 className="text-base font-bold text-slate-900 dark:text-white font-heading">
              Propose Rejection (Human Approval Required)
            </h3>
            <p className="text-xs text-slate-600 dark:text-slate-300">
              Submitting this queues <strong className="text-slate-900 dark:text-white">{proposeTarget.display_name}</strong>{' '}
              (<span className="font-mono">{proposeTarget.resume_id}</span>) for mandatory sign-off by an Approver.
            </p>
            <div>
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1">
                Reason (logged in audit chain)
              </label>
              <textarea
                rows={3}
                value={proposeReason}
                onChange={(e) => setProposeReason(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 px-3 py-2 text-xs outline-none focus:border-indigo-500"
              />
            </div>
            <div className="flex justify-end gap-2">
              <Button variant="outline" size="sm" onClick={() => setProposeTarget(null)}>Cancel</Button>
              <Button
                size="sm"
                onClick={() =>
                  proposeMut.mutate({ cand: proposeTarget, action: 'reject', reason: proposeReason })
                }
                disabled={!proposeReason.trim() || proposeMut.isPending}
                className="bg-rose-600 hover:bg-rose-700 text-white"
              >
                {proposeMut.isPending ? 'Submitting...' : 'Send to Approvals Queue'}
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* Agent Trace Modal (Visual Pipeline Stepper) */}
      {showTrace && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 backdrop-blur-sm p-4" role="dialog" aria-modal="true">
          <div className="w-full max-w-4xl bg-white dark:bg-[#111827] rounded-2xl border border-slate-200 dark:border-slate-800 shadow-2xl overflow-hidden max-h-[85vh] flex flex-col">
            <div className="px-5 py-3.5 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between bg-slate-50 dark:bg-slate-900">
              <div>
                <h3 className="text-sm font-bold text-slate-900 dark:text-white font-heading">6-Agent State Machine Trace</h3>
                <p className="font-mono text-[11px] text-slate-500 dark:text-slate-400">
                  Run {selectedRunId} · State: {trace?.current_state || 'loading...'}
                </p>
              </div>
              <button
                type="button"
                onClick={() => setShowTrace(false)}
                aria-label="Close trace modal"
                className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-200 dark:hover:bg-slate-800"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 overflow-y-auto">
              {traceLoading ? (
                <div className="h-40 bg-slate-100 dark:bg-slate-800 rounded-xl animate-pulse" />
              ) : (
                <AgentPipelineStepper steps={trace?.steps || []} />
              )}
            </div>
          </div>
        </div>
      )}

      {/* Explanation Drawer */}
      <ExplanationDrawer
        runId={selectedRunId}
        jobId={detail?.run?.job_id || selectedJobId}
        candidate={drawerCand}
        nextCandidate={nextCand}
        onClose={() => setDrawerCandidateIdx(null)}
        onProposeReject={(cand) => {
          setDrawerCandidateIdx(null)
          setProposeTarget(cand)
        }}
      />

      <CompareModal data={compareData} onClose={() => setCompareData(null)} />
    </AppShell>
  )
}

export default function ShortlistPage() {
  return (
    <Suspense fallback={<div className="p-8 text-sm text-slate-500">Loading shortlist...</div>}>
      <ShortlistContent />
    </Suspense>
  )
}
