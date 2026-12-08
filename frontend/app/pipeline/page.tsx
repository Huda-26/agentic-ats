'use client'

import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AppShell } from '@/components/AppShell'
import { listJobsApi, listPipelineApi, listScorecardsApi, movePipelineStageApi, queueOutboxApi } from '@/lib/api'
import { ArrowRight, Calendar, ClipboardCheck, GripVertical, Kanban, MessageSquare, Star, X } from 'lucide-react'

const STAGE_META: Record<string, { label: string; badge: string }> = {
  applied: { label: 'Applied', badge: 'bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300' },
  screened: { label: 'Screened', badge: 'bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300' },
  technical_interview: { label: 'Tech Interview', badge: 'bg-violet-50 dark:bg-violet-950/60 text-violet-700 dark:text-violet-300' },
  final_interview: { label: 'Final Loop', badge: 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300' },
  offer: { label: 'Offer (HITL)', badge: 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300' },
  hired: { label: 'Hired', badge: 'bg-emerald-100 dark:bg-emerald-900/60 text-emerald-800 dark:text-emerald-200' },
  rejected_approved: { label: 'Rejected (HITL)', badge: 'bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300' },
}

const NEXT_STAGE: Record<string, string> = {
  applied: 'screened',
  screened: 'technical_interview',
  technical_interview: 'final_interview',
  final_interview: 'offer',
  offer: 'hired',
}

export default function PipelinePage() {
  const qc = useQueryClient()
  const [jobFilter, setJobFilter] = useState<string>('')
  const [inspectResumeId, setInspectResumeId] = useState<string | null>(null)
  const [moveError, setMoveError] = useState<string | null>(null)
  const [dragItem, setDragItem] = useState<any | null>(null)
  const [dragOverStage, setDragOverStage] = useState<string | null>(null)
  const [scheduleTarget, setScheduleTarget] = useState<any | null>(null)
  const [slotTime, setSlotTime] = useState('Thu, Dec 10 · 11:00 AM UTC')
  const [scheduleNotice, setScheduleNotice] = useState<string | null>(null)

  const { data: jobs } = useQuery({ queryKey: ['jobs'], queryFn: listJobsApi })
  const { data: board, isLoading } = useQuery({
    queryKey: ['pipeline', jobFilter],
    queryFn: () => listPipelineApi(jobFilter || undefined),
  })
  const { data: scorecards } = useQuery({
    queryKey: ['scorecards', inspectResumeId],
    queryFn: () => listScorecardsApi(inspectResumeId!),
    enabled: Boolean(inspectResumeId),
  })

  const moveMut = useMutation({
    mutationFn: movePipelineStageApi,
    onSuccess: () => {
      setMoveError(null)
      qc.invalidateQueries({ queryKey: ['pipeline'] })
    },
    onError: (err: any) => {
      setMoveError(err?.response?.data?.detail || 'Stage transition blocked')
    },
  })

  const scheduleMut = useMutation({
    mutationFn: () =>
      queueOutboxApi({
        job_id: scheduleTarget.job_id,
        resume_id: scheduleTarget.resume_id,
        run_id: scheduleTarget.run_id,
        recipient_name: scheduleTarget.candidate_name,
        subject: `Interview Invitation: ${scheduleTarget.job_id} (${slotTime})`,
        body: `Hello ${scheduleTarget.candidate_name},\n\nWe would like to invite you to an interview for role ${scheduleTarget.job_id}.\nProposed Time Slot: ${slotTime}\n\nPlease reply to confirm or suggest an alternative window.`,
        category: 'outreach',
      }),
    onSuccess: () => {
      setScheduleNotice(`Queued interview invite draft for ${scheduleTarget?.candidate_name} in Approvals & Outbox.`)
      setScheduleTarget(null)
      qc.invalidateQueries({ queryKey: ['outbox'] })
    },
  })

  const stages = board?.stages || ['applied', 'screened', 'technical_interview', 'final_interview', 'offer', 'hired']
  const items = board?.items || []

  return (
    <AppShell>
      <div className="flex flex-wrap items-center justify-between gap-4 mb-5">
        <div>
          <h1 className="text-lg font-bold text-slate-900 dark:text-white flex items-center gap-2 font-heading">
            <Kanban className="w-5 h-5 text-indigo-600 dark:text-indigo-400" /> Candidate Pipeline Board &amp; Scorecards
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400">
            Track post-shortlist interviews, review human interviewer rubrics, and enforce HITL approval gates before Offer/Reject stages.
          </p>
        </div>

        <select
          aria-label="Filter pipeline by job"
          value={jobFilter}
          onChange={(e) => setJobFilter(e.target.value)}
          className="w-full sm:w-auto max-w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-[#111827] text-slate-900 dark:text-slate-100 px-3 py-1.5 text-xs outline-none focus:border-indigo-500"
        >
          <option value="">All Job Pipelines</option>
          {(jobs || []).map((j) => (
            <option key={j.id} value={j.id}>
              {j.id} — {j.title}
            </option>
          ))}
        </select>
      </div>

      {scheduleNotice && (
        <div role="status" className="mb-4 rounded-xl bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800 px-4 py-3 text-xs text-emerald-800 dark:text-emerald-300 flex items-center justify-between">
          <span>{scheduleNotice}</span>
          <button type="button" onClick={() => setScheduleNotice(null)} className="font-semibold hover:underline">Dismiss</button>
        </div>
      )}

      {moveError && (
        <div role="alert" className="mb-4 rounded-xl bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 px-4 py-3 text-xs text-rose-700 dark:text-rose-300 flex items-center justify-between">
          <span>{moveError}</span>
          <button type="button" onClick={() => setMoveError(null)} className="font-semibold hover:underline">Dismiss</button>
        </div>
      )}

      {isLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-3 lg:grid-cols-6 gap-3 animate-pulse">
          {[...Array(6)].map((_, i) => (
            <div key={i} className="h-72 bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800" />
          ))}
        </div>
      ) : (
        <div className="flex lg:grid lg:grid-cols-4 xl:grid-cols-7 gap-3 overflow-x-auto pb-2">
          {stages.map((st) => {
            const meta = STAGE_META[st] || { label: st, badge: 'bg-slate-100 text-slate-700' }
            const colItems = items.filter((it) => it.stage === st)
            return (
              <div
                key={st}
                onDragOver={(e) => {
                  e.preventDefault()
                  setDragOverStage(st)
                }}
                onDragLeave={() => setDragOverStage(null)}
                onDrop={(e) => {
                  e.preventDefault()
                  setDragOverStage(null)
                  if (dragItem && dragItem.stage !== st) {
                    moveMut.mutate({
                      job_id: dragItem.job_id,
                      resume_id: dragItem.resume_id,
                      run_id: dragItem.run_id,
                      stage: st,
                    })
                  }
                  setDragItem(null)
                }}
                className={`w-[260px] lg:w-auto shrink-0 rounded-xl border p-2.5 flex flex-col min-h-[340px] lg:min-h-[420px] transition-colors ${
                  dragOverStage === st
                    ? 'bg-indigo-50/80 dark:bg-indigo-950/40 border-indigo-400 dark:border-indigo-600'
                    : 'bg-slate-100/70 dark:bg-[#111827]/70 border-slate-200 dark:border-slate-800'
                }`}
              >
                <div className="flex items-center justify-between px-1 pb-2.5 mb-2 border-b border-slate-200 dark:border-slate-800">
                  <span className={`px-2 py-0.5 rounded-md text-[11px] font-semibold ${meta.badge}`}>
                    {meta.label}
                  </span>
                  <span className="font-mono text-[11px] font-bold text-slate-400 tabular-nums">
                    {colItems.length}
                  </span>
                </div>

                <div className="space-y-2 flex-1">
                  {colItems.length === 0 ? (
                    <div className="text-[11px] text-slate-400 text-center py-6">Drop candidate here</div>
                  ) : (
                    colItems.map((it) => {
                      const next = NEXT_STAGE[it.stage]
                      return (
                        <div
                          key={it.id}
                          draggable
                          onDragStart={() => setDragItem(it)}
                          onDragEnd={() => {
                            setDragItem(null)
                            setDragOverStage(null)
                          }}
                          className="bg-white dark:bg-slate-900 rounded-lg border border-slate-200 dark:border-slate-800 p-3 space-y-2 shadow-sm cursor-grab active:cursor-grabbing hover:border-indigo-300 dark:hover:border-indigo-700"
                        >
                          <div className="flex items-start justify-between gap-1.5">
                            <div className="min-w-0">
                              <div className="text-xs font-bold text-slate-900 dark:text-white truncate">{it.candidate_name}</div>
                              <div className="font-mono text-[10px] text-slate-400">
                                {it.resume_id} · {it.job_id}
                              </div>
                            </div>
                            <GripVertical className="w-3.5 h-3.5 text-slate-300 shrink-0 mt-0.5" />
                          </div>
                          {it.notes && (
                            <p className="text-[11px] text-slate-600 dark:text-slate-300 line-clamp-2">{it.notes}</p>
                          )}
                          <div className="flex flex-wrap items-center justify-between gap-1.5 pt-1 border-t border-slate-100 dark:border-slate-800">
                            <button
                              type="button"
                              onClick={() => setInspectResumeId(it.resume_id)}
                              className="inline-flex items-center gap-1 text-[10px] font-semibold text-indigo-600 dark:text-indigo-400 hover:underline"
                            >
                              <ClipboardCheck className="w-3 h-3" /> {it.scorecard_count}
                            </button>
                            <button
                              type="button"
                              onClick={() => setScheduleTarget(it)}
                              className="inline-flex items-center gap-1 text-[10px] font-semibold text-slate-600 dark:text-slate-300 hover:text-indigo-600"
                            >
                              <Calendar className="w-3 h-3" /> Invite
                            </button>
                            {next && (
                              <button
                                type="button"
                                onClick={() =>
                                  moveMut.mutate({
                                    job_id: it.job_id,
                                    resume_id: it.resume_id,
                                    run_id: it.run_id,
                                    stage: next,
                                  })
                                }
                                title={`Advance to ${next}`}
                                className="inline-flex items-center gap-0.5 text-[10px] font-semibold text-emerald-600 dark:text-emerald-400 hover:underline"
                              >
                                Advance <ArrowRight className="w-3 h-3" />
                              </button>
                            )}
                          </div>
                        </div>
                      )
                    })
                  )}
                </div>
              </div>
            )
          })}
        </div>
      )}

      {/* Schedule Interview Modal */}
      {scheduleTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 backdrop-blur-sm p-4" role="dialog" aria-modal="true">
          <div className="w-full max-w-md bg-white dark:bg-[#111827] rounded-2xl border border-slate-200 dark:border-slate-800 shadow-2xl overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between bg-slate-50 dark:bg-slate-900">
              <div>
                <h2 className="text-sm font-bold text-slate-900 dark:text-white font-heading">Queue Interview Invite</h2>
                <p className="font-mono text-[11px] text-slate-400">{scheduleTarget.candidate_name} · {scheduleTarget.job_id}</p>
              </div>
              <button type="button" onClick={() => setScheduleTarget(null)} className="p-1 rounded-lg text-slate-500 hover:bg-slate-200 dark:hover:bg-slate-800">
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 space-y-3 text-xs">
              <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-300">Proposed Time Slot</label>
              <input
                type="text"
                value={slotTime}
                onChange={(e) => setSlotTime(e.target.value)}
                className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-xs outline-none focus:border-indigo-500"
              />
              <p className="text-[11px] text-slate-400">
                Drafts an HITL-gated invite inside Approvals &rarr; Comms Outbox so recruiters/approvers review before dispatch.
              </p>
              <div className="flex justify-end gap-2 pt-2">
                <button type="button" onClick={() => setScheduleTarget(null)} className="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700">Cancel</button>
                <button
                  type="button"
                  onClick={() => scheduleMut.mutate()}
                  disabled={scheduleMut.isPending}
                  className="px-4 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white font-semibold disabled:opacity-50"
                >
                  {scheduleMut.isPending ? 'Queueing...' : 'Queue Draft'}
                </button>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Scorecards Modal */}
      {inspectResumeId && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 backdrop-blur-sm p-4" role="dialog" aria-modal="true">
          <div className="w-full max-w-lg bg-white dark:bg-[#111827] rounded-2xl border border-slate-200 dark:border-slate-800 shadow-2xl overflow-hidden">
            <div className="px-5 py-3.5 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between bg-slate-50 dark:bg-slate-900">
              <div>
                <h2 className="text-sm font-bold text-slate-900 dark:text-white font-heading">Interview Scorecards</h2>
                <p className="font-mono text-[11px] text-slate-400">Candidate {inspectResumeId}</p>
              </div>
              <button
                type="button"
                onClick={() => setInspectResumeId(null)}
                className="p-1 rounded-lg text-slate-500 hover:bg-slate-200 dark:hover:bg-slate-800"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
            <div className="p-5 max-h-[70vh] overflow-y-auto space-y-3 text-xs">
              {!scorecards?.length ? (
                <div className="text-center py-6 text-slate-500">
                  No interview scorecards recorded yet. Submit one from Shortlist &rarr; Explain &rarr; Scorecard.
                </div>
              ) : (
                scorecards.map((sc) => (
                  <div key={sc.id} className="rounded-xl border border-slate-200 dark:border-slate-800 p-3.5 space-y-1.5">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-slate-900 dark:text-white flex items-center gap-1.5">
                        <MessageSquare className="w-3.5 h-3.5 text-indigo-500" /> {sc.interviewer} ({sc.job_id})
                      </span>
                      <span className="inline-flex items-center gap-1 font-mono font-bold text-amber-500">
                        <Star className="w-3.5 h-3.5 fill-amber-400" /> {sc.overall_rating}/5 · {sc.recommendation}
                      </span>
                    </div>
                    {sc.notes && <p className="text-slate-600 dark:text-slate-300">{sc.notes}</p>}
                  </div>
                ))
              )}
            </div>
          </div>
        </div>
      )}
    </AppShell>
  )
}
