'use client'

import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import {
  generateCandidateFeedbackApi,
  generateInterviewKitApi,
  generateMobilityApi,
  generateRecruiterBriefApi,
  generateTransparencyNoticeApi,
  getResumePageImageUrl,
  listScorecardsApi,
  queueOutboxApi,
  rateHumanQrelApi,
  submitScorecardApi,
} from '@/lib/api'
import {
  AlertTriangle,
  Award,
  CheckCircle2,
  ClipboardCheck,
  Compass,
  Cpu,
  FileCheck2,
  FileText,
  Image as ImageIcon,
  Mail,
  MessageSquare,
  Scale,
  Send,
  ShieldAlert,
  Sparkles,
  Star,
  ThumbsDown,
  ThumbsUp,
  X,
  XCircle,
} from 'lucide-react'

interface ExplanationDrawerProps {
  runId?: string | null
  jobId?: string | null
  candidate: any | null
  nextCandidate?: any | null
  onClose: () => void
  onProposeReject?: (candidate: any) => void
}

type LeftTab = 'evidence' | 'interview' | 'brief' | 'mobility' | 'scorecard'

export function ExplanationDrawer({
  runId,
  jobId,
  candidate,
  nextCandidate,
  onClose,
  onProposeReject,
}: ExplanationDrawerProps) {
  const qc = useQueryClient()
  const [activeSpanId, setActiveSpanId] = useState<string | null>(null)
  const [viewerMode, setViewerMode] = useState<'text' | 'pdf'>('text')
  const [leftTab, setLeftTab] = useState<LeftTab>('evidence')
  const [pageDims, setPageDims] = useState<{ w: number; h: number }>({ w: 595, h: 842 })

  const [interviewKit, setInterviewKit] = useState<any | null>(null)
  const [recruiterBrief, setRecruiterBrief] = useState<any | null>(null)
  const [mobilityData, setMobilityData] = useState<any | null>(null)
  const [feedbackData, setFeedbackData] = useState<any | null>(null)
  const [noticeData, setNoticeData] = useState<any | null>(null)
  const [outboxQueuedMsg, setOutboxQueuedMsg] = useState<string | null>(null)
  const [qrelMsg, setQrelMsg] = useState<string | null>(null)

  const [scRating, setScRating] = useState<number>(4)
  const [scRec, setScRec] = useState<string>('yes')
  const [scNotes, setScNotes] = useState<string>('')

  useEffect(() => {
    setActiveSpanId(null)
    setInterviewKit(null)
    setRecruiterBrief(null)
    setMobilityData(null)
    setFeedbackData(null)
    setNoticeData(null)
    setOutboxQueuedMsg(null)
    setQrelMsg(null)
    setViewerMode('text')
    setLeftTab('evidence')
  }, [candidate?.resume_id])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  const kitMut = useMutation({
    mutationFn: () => generateInterviewKitApi(runId!, candidate.resume_id),
    onSuccess: (res) => setInterviewKit(res),
  })

  const briefMut = useMutation({
    mutationFn: () => generateRecruiterBriefApi(runId!, candidate.resume_id),
    onSuccess: (res) => setRecruiterBrief(res),
  })

  const mobilityMut = useMutation({
    mutationFn: () => generateMobilityApi(runId!, candidate.resume_id),
    onSuccess: (res) => setMobilityData(res),
  })

  const feedbackMut = useMutation({
    mutationFn: () => generateCandidateFeedbackApi(runId!, candidate.resume_id),
    onSuccess: (res) => setFeedbackData(res),
  })

  const noticeMut = useMutation({
    mutationFn: () => generateTransparencyNoticeApi(runId!, candidate.resume_id),
    onSuccess: (res) => setNoticeData(res),
  })

  const queueEmailMut = useMutation({
    mutationFn: (payload: { subject: string; body: string; category: string }) =>
      queueOutboxApi({
        job_id: jobId,
        resume_id: candidate.resume_id,
        run_id: runId,
        recipient_name: candidate.display_name,
        subject: payload.subject,
        body: payload.body,
        category: payload.category,
      }),
    onSuccess: () => {
      setOutboxQueuedMsg('Queued in Approvals -> Comms Outbox for human dispatch.')
      qc.invalidateQueries({ queryKey: ['outbox'] })
    },
  })

  const qrelMut = useMutation({
    mutationFn: (label: number) =>
      rateHumanQrelApi({
        job_id: jobId || 'J01',
        resume_id: candidate.resume_id,
        label,
        note: `Graded from shortlist rank #${candidate.rank}`,
      }),
    onSuccess: (res, label) => {
      setQrelMsg(`Saved human judgment (${label}/3). Live nDCG@10: ${res.metrics?.ndcg10_mean ?? '—'}`)
      qc.invalidateQueries({ queryKey: ['human-qrels'] })
    },
  })

  const { data: scorecards } = useQuery({
    queryKey: ['scorecards', candidate?.resume_id],
    queryFn: () => listScorecardsApi(candidate.resume_id),
    enabled: Boolean(candidate?.resume_id) && leftTab === 'scorecard',
  })

  const scorecardMut = useMutation({
    mutationFn: () =>
      submitScorecardApi(runId!, candidate.resume_id, {
        overall_rating: scRating,
        recommendation: scRec,
        question_scores: [],
        notes: scNotes,
      }),
    onSuccess: () => {
      setScNotes('')
      qc.invalidateQueries({ queryKey: ['scorecards', candidate?.resume_id] })
      qc.invalidateQueries({ queryKey: ['pipeline'] })
    },
  })

  useEffect(() => {
    if (viewerMode !== 'pdf' || !candidate) return
    const url = getResumePageImageUrl(candidate.resume_id, 1)
    fetch(url)
      .then((r) => {
        const w = parseFloat(r.headers.get('X-Page-Width') || '595')
        const h = parseFloat(r.headers.get('X-Page-Height') || '842')
        if (w > 0 && h > 0) setPageDims({ w, h })
      })
      .catch(() => {})
  }, [viewerMode, candidate])

  if (!candidate) return null
  const exp = candidate.explanation
  const sub = candidate.subscores
  const resumeText: string = candidate.resume_text || ''

  const allSpans: Array<{
    start: number
    end: number
    span_id: string
    criterion: string
    bbox?: number[] | null
    page?: number
  }> = []
  for (const crit of exp?.criteria || []) {
    for (const sp of crit.evidence || []) {
      if (typeof sp.char_start === 'number' && typeof sp.char_end === 'number' && sp.char_end > sp.char_start) {
        allSpans.push({
          start: sp.char_start,
          end: sp.char_end,
          span_id: sp.span_id || `${sp.char_start}:${sp.char_end}`,
          criterion: crit.criterion,
          bbox: sp.bbox,
          page: sp.page || 1,
        })
      }
    }
  }
  allSpans.sort((a, b) => a.start - b.start || a.end - b.end)

  const segments: Array<{ text: string; highlight?: { span_id: string; criterion: string } }> = []
  let cursor = 0
  for (const sp of allSpans) {
    if (sp.start < cursor) continue
    if (sp.start > cursor) {
      segments.push({ text: resumeText.slice(cursor, sp.start) })
    }
    segments.push({
      text: resumeText.slice(sp.start, sp.end),
      highlight: { span_id: sp.span_id, criterion: sp.criterion },
    })
    cursor = sp.end
  }
  if (cursor < resumeText.length) {
    segments.push({ text: resumeText.slice(cursor) })
  }

  const bboxSpans = allSpans.filter((s) => Array.isArray(s.bbox) && s.bbox.length === 4 && (s.page || 1) === 1)

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-950/60 backdrop-blur-xs"
      role="dialog"
      aria-modal="true"
      aria-label="Candidate explanation drawer"
    >
      <div className="w-full max-w-6xl bg-white dark:bg-[#0B0F17] h-full shadow-2xl flex flex-col overflow-hidden border-l border-slate-200 dark:border-slate-800">
        {/* Header */}
        <div className="px-4 sm:px-6 py-3 sm:py-3.5 border-b border-slate-200 dark:border-slate-800 flex flex-wrap items-center justify-between gap-2.5 bg-slate-50 dark:bg-[#111827]">
          <div>
            <div className="font-mono text-xs font-semibold text-indigo-600 dark:text-indigo-400 tabular-nums">
              Rank #{candidate.rank} · {candidate.resume_id} · Overall {(candidate.overall_score * 100).toFixed(1)}%
            </div>
            <h2 className="text-lg font-bold text-slate-900 dark:text-white font-heading">{candidate.display_name}</h2>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {/* Human QREL Grader */}
            <div className="inline-flex items-center gap-1 rounded-lg border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-900 px-2 py-1 text-[11px]">
              <span className="text-slate-400 mr-1">QREL:</span>
              <button
                type="button"
                onClick={() => qrelMut.mutate(3)}
                title="Rate Ideal Match (3)"
                className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 font-semibold hover:bg-emerald-100"
              >
                <ThumbsUp className="w-3 h-3" /> Ideal
              </button>
              <button
                type="button"
                onClick={() => qrelMut.mutate(0)}
                title="Rate Poor Fit (0)"
                className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300 font-semibold hover:bg-rose-100"
              >
                <ThumbsDown className="w-3 h-3" /> Poor
              </button>
            </div>

            {onProposeReject &&
              (candidate.decision_status === 'shortlisted' || candidate.decision_status === 'recommended_reject') && (
                <button
                  type="button"
                  onClick={() => onProposeReject(candidate)}
                  className="px-3 py-1.5 rounded-lg border border-rose-200 dark:border-rose-800 bg-rose-50 dark:bg-rose-950/50 text-rose-700 dark:text-rose-300 text-xs font-semibold hover:bg-rose-100 dark:hover:bg-rose-900/60"
                >
                  Propose Reject (HITL)
                </button>
              )}
            <button
              type="button"
              onClick={onClose}
              aria-label="Close drawer"
              className="p-2 rounded-lg text-slate-500 hover:bg-slate-200 dark:hover:bg-slate-800 hover:text-slate-900 dark:hover:text-white"
            >
              <X className="w-5 h-5" />
            </button>
          </div>
        </div>

        {(qrelMsg || outboxQueuedMsg) && (
          <div className="px-6 py-2 bg-emerald-50 dark:bg-emerald-950/40 border-b border-emerald-200 dark:border-emerald-800 text-xs text-emerald-800 dark:text-emerald-300 font-medium flex flex-wrap items-center justify-between gap-2">
            {outboxQueuedMsg && <span>{outboxQueuedMsg}</span>}
            {qrelMsg && <span>{qrelMsg}</span>}
          </div>
        )}

        {/* Body */}
        <div className="flex-1 overflow-y-auto lg:overflow-hidden grid grid-cols-1 lg:grid-cols-12">
          {/* Left Pane: 5-Tab Agentic & Governance Workspace */}
          <div className="lg:col-span-6 flex flex-col lg:overflow-hidden border-b lg:border-b-0 lg:border-r border-slate-200 dark:border-slate-800 bg-white dark:bg-[#111827]">
            <div className="px-3 sm:px-4 pt-2.5 pb-0 border-b border-slate-200 dark:border-slate-800 flex items-center gap-1 overflow-x-auto bg-slate-50/70 dark:bg-slate-900/50">
              {[
                { id: 'evidence', label: 'Evidence & Score', icon: Scale },
                { id: 'interview', label: 'AI Interview Kit', icon: MessageSquare },
                { id: 'brief', label: 'Brief & Outreach', icon: Mail },
                { id: 'mobility', label: 'Mobility & Coach', icon: Compass },
                { id: 'scorecard', label: 'Scorecard', icon: ClipboardCheck },
              ].map((t) => {
                const Icon = t.icon
                return (
                  <button
                    key={t.id}
                    type="button"
                    onClick={() => setLeftTab(t.id as LeftTab)}
                    className={`inline-flex items-center gap-1.5 px-2.5 py-2 text-[11px] font-semibold border-b-2 whitespace-nowrap transition-colors ${
                      leftTab === t.id
                        ? 'border-indigo-600 text-indigo-600 dark:text-indigo-400'
                        : 'border-transparent text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
                    }`}
                  >
                    <Icon className="w-3.5 h-3.5" /> {t.label}
                  </button>
                )
              })}
            </div>

            <div className="flex-1 p-4 sm:p-6 lg:overflow-y-auto space-y-5">
              {leftTab === 'evidence' && (
                <>
                  <div>
                    <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 mb-2.5">
                      Decomposed Score ({exp.scoring_config_version})
                    </h3>
                    <div className="grid grid-cols-2 gap-2.5 text-xs">
                      {[
                        ['Must-have coverage', sub.must_have_coverage, exp.weights.must_have_coverage, 'bg-indigo-600'],
                        ['Experience fit', sub.experience_fit, exp.weights.experience_fit, 'bg-emerald-500'],
                        ['Semantic relevance', sub.semantic_relevance, exp.weights.semantic_relevance, 'bg-violet-500'],
                        ['Evidence strength', sub.evidence_strength, exp.weights.evidence_strength, 'bg-teal-500'],
                        ['Nice-to-have', sub.nice_to_have_coverage, exp.weights.nice_to_have_coverage, 'bg-indigo-400'],
                      ].map(([label, val, w, barCls]: any) => (
                        <div key={label} className="rounded-xl border border-slate-200 dark:border-slate-800 p-2.5 bg-slate-50/40 dark:bg-slate-900/40">
                          <div className="flex justify-between text-slate-600 dark:text-slate-300 mb-1">
                            <span>
                              {label} <span className="font-mono text-[10px] text-slate-400">(w={w})</span>
                            </span>
                            <span className="font-mono tabular-nums font-bold text-slate-900 dark:text-white">
                              {(val * 100).toFixed(0)}%
                            </span>
                          </div>
                          <div className="h-1.5 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                            <div className={`h-full ${barCls}`} style={{ width: `${Math.round(val * 100)}%` }} />
                          </div>
                        </div>
                      ))}
                      <div className="rounded-xl border border-rose-200 dark:border-rose-800/70 bg-rose-50/60 dark:bg-rose-950/30 p-2.5">
                        <div className="text-rose-700 dark:text-rose-300 font-semibold">Penalties applied</div>
                        <div className="font-mono tabular-nums text-[11px] text-rose-600 dark:text-rose-400 mt-0.5">
                          Stuffing: -{(sub.stuffing_penalty * 100).toFixed(1)}% · Injection: -{(sub.injection_flag_penalty * 100).toFixed(1)}%
                        </div>
                      </div>
                    </div>
                    {candidate.flags?.must_have_capped && (
                      <div className="mt-2.5 rounded-xl bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 text-amber-800 dark:text-amber-300 text-xs px-3 py-2">
                        Score capped at <span className="font-mono font-bold">59%</span> by must-have gate because required criteria are missing:{' '}
                        {candidate.must_have_gaps.join(', ')}
                      </div>
                    )}
                  </div>

                  {nextCandidate && (
                    <div className="rounded-xl bg-indigo-50/70 dark:bg-indigo-950/40 border border-indigo-200 dark:border-indigo-800 p-3 text-xs text-indigo-950 dark:text-indigo-200">
                      <span className="font-bold">
                        Why #{candidate.rank} beats #{nextCandidate.rank} ({nextCandidate.display_name}):{' '}
                      </span>
                      Score <span className="font-mono font-semibold">{(candidate.overall_score * 100).toFixed(1)}%</span> vs{' '}
                      <span className="font-mono font-semibold">{(nextCandidate.overall_score * 100).toFixed(1)}%</span> —
                      must-have <span className="font-mono">{(sub.must_have_coverage * 100).toFixed(0)}%</span> vs{' '}
                      <span className="font-mono">{(nextCandidate.subscores.must_have_coverage * 100).toFixed(0)}%</span>.
                    </div>
                  )}

                  <div>
                    <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 mb-2.5">
                      Per-Criterion Evidence Spans (click span to highlight)
                    </h3>
                    <div className="space-y-2.5">
                      {(exp?.criteria || []).map((crit: any, idx: number) => (
                        <div key={idx} className="rounded-xl border border-slate-200 dark:border-slate-800 p-3">
                          <div className="flex items-center justify-between gap-2">
                            <span className="text-xs font-semibold text-slate-900 dark:text-white">{crit.criterion}</span>
                            <span
                              className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-semibold ${
                                crit.status === 'met'
                                  ? 'bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300'
                                  : crit.status === 'partial'
                                  ? 'bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300'
                                  : 'bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300'
                              }`}
                            >
                              {crit.status === 'met' && <CheckCircle2 className="w-3 h-3" />}
                              {crit.status === 'partial' && <AlertTriangle className="w-3 h-3" />}
                              {crit.status === 'gap' && <XCircle className="w-3 h-3" />}
                              {crit.status}
                            </span>
                          </div>
                          <p className="text-[11px] text-slate-500 dark:text-slate-400 mt-1">{crit.note}</p>
                          {crit.evidence?.length > 0 && (
                            <div className="flex flex-wrap gap-1.5 mt-2">
                              {crit.evidence.map((sp: any) => (
                                <button
                                  key={sp.span_id}
                                  type="button"
                                  onClick={() => setActiveSpanId(sp.span_id)}
                                  className={`px-2 py-0.5 rounded-md text-[11px] border transition-colors text-left ${
                                    activeSpanId === sp.span_id
                                      ? 'bg-indigo-600 text-white border-indigo-600'
                                      : 'bg-indigo-50/70 dark:bg-indigo-950/50 text-indigo-900 dark:text-indigo-200 border-indigo-200 dark:border-indigo-800 hover:bg-indigo-100'
                                  }`}
                                >
                                  <span className="font-mono">p.{sp.page} [{sp.char_start}:{sp.char_end}]</span> &ldquo;{sp.text}&rdquo;
                                </button>
                              ))}
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="rounded-xl bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 p-3 text-[11px] text-slate-600 dark:text-slate-400 space-y-1">
                    <div className="font-semibold text-slate-800 dark:text-slate-200 flex items-center gap-1">
                      <Cpu className="w-3.5 h-3.5 text-indigo-500" /> Models &amp; Provenance Metadata
                    </div>
                    <div className="font-mono">Models used: {(exp.model_ids_used || []).join(', ')}</div>
                    <div className="font-mono">
                      Index version: {exp.index_version} · Trace ID: {exp.trace_id}
                    </div>
                  </div>
                </>
              )}

              {leftTab === 'interview' && (
                <div className="space-y-4">
                  <div className="rounded-xl border border-indigo-200 dark:border-indigo-800 bg-indigo-50/60 dark:bg-indigo-950/40 p-4 flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <div className="text-xs font-bold text-indigo-950 dark:text-indigo-200 flex items-center gap-1.5">
                        <Sparkles className="w-4 h-4 text-indigo-600 dark:text-indigo-400" /> InterviewerAgent (Grounded in Verified Spans)
                      </div>
                      <p className="text-[11px] text-slate-600 dark:text-slate-400 mt-0.5">
                        Generates targeted verification questions probing candidate gaps and claimed experience.
                      </p>
                    </div>
                    {runId && (
                      <button
                        type="button"
                        onClick={() => kitMut.mutate()}
                        disabled={kitMut.isPending}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold disabled:opacity-50"
                      >
                        <MessageSquare className="w-3.5 h-3.5" />
                        {kitMut.isPending ? 'Generating...' : interviewKit ? 'Regenerate Kit' : 'Generate Interview Kit'}
                      </button>
                    )}
                  </div>

                  {!interviewKit ? (
                    <div className="rounded-xl border border-dashed border-slate-200 dark:border-slate-800 p-8 text-center text-xs text-slate-500">
                      Click <strong>Generate Interview Kit</strong> to synthesize tailored technical and gap-probing questions.
                    </div>
                  ) : (
                    <div className="space-y-3">
                      <div className="flex items-center justify-between text-xs">
                        <span className="font-bold text-slate-900 dark:text-white">Tailored Interview Questions</span>
                        <span className="font-mono text-[11px] text-emerald-600 dark:text-emerald-400">{interviewKit.model_id_used}</span>
                      </div>
                      {(interviewKit.questions || []).map((q: any, i: number) => (
                        <div key={i} className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/40 dark:bg-slate-900/50 p-3.5 space-y-1 text-xs">
                          <div className="font-mono text-[10px] font-bold uppercase text-indigo-600 dark:text-indigo-400">
                            {q.category}
                          </div>
                          <div className="font-semibold text-slate-900 dark:text-white">{q.question}</div>
                          <div className="text-[11px] text-slate-500 dark:text-slate-400">
                            <span className="font-semibold text-emerald-700 dark:text-emerald-400">Look for:</span> {q.what_to_look_for}
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {leftTab === 'brief' && (
                <div className="space-y-4">
                  <div className="rounded-xl border border-indigo-200 dark:border-indigo-800 bg-indigo-50/60 dark:bg-indigo-950/40 p-4 flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <div className="text-xs font-bold text-indigo-950 dark:text-indigo-200 flex items-center gap-1.5">
                        <Sparkles className="w-4 h-4 text-indigo-600 dark:text-indigo-400" /> RecruiterBriefAgent (Human-Reviewed Outreach)
                      </div>
                      <p className="text-[11px] text-slate-600 dark:text-slate-400 mt-0.5">
                        Synthesizes an executive hiring manager summary and a draft candidate email.
                      </p>
                    </div>
                    {runId && (
                      <button
                        type="button"
                        onClick={() => briefMut.mutate()}
                        disabled={briefMut.isPending}
                        className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold disabled:opacity-50"
                      >
                        <Mail className="w-3.5 h-3.5" />
                        {briefMut.isPending ? 'Drafting...' : recruiterBrief ? 'Regenerate Brief' : 'Generate Brief & Email'}
                      </button>
                    )}
                  </div>

                  {!recruiterBrief ? (
                    <div className="rounded-xl border border-dashed border-slate-200 dark:border-slate-800 p-8 text-center text-xs text-slate-500">
                      Click <strong>Generate Brief &amp; Email</strong> to draft the hiring manager brief and outreach message.
                    </div>
                  ) : (
                    <div className="space-y-3 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-slate-900 dark:text-white">Executive Brief &amp; Draft Outreach</span>
                        <span className="font-mono text-[11px] text-emerald-600 dark:text-emerald-400">{recruiterBrief.model_id_used}</span>
                      </div>
                      <p className="text-slate-700 dark:text-slate-300 leading-relaxed">{recruiterBrief.executive_summary}</p>
                      <div className="rounded-xl bg-emerald-50/70 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800 p-3 text-[11px] text-emerald-800 dark:text-emerald-300">
                        <strong>Strengths:</strong> {(recruiterBrief.strengths || []).join(' · ')}
                      </div>
                      <div className="rounded-xl bg-amber-50/70 dark:bg-amber-950/30 border border-amber-200 dark:border-amber-800 p-3 text-[11px] text-amber-800 dark:text-amber-300">
                        <strong>Risks / Gaps:</strong> {(recruiterBrief.risks_and_gaps || []).join(' · ')}
                      </div>
                      {recruiterBrief.draft_outreach && (
                        <div className="rounded-xl bg-slate-50 dark:bg-slate-900/70 border border-slate-200 dark:border-slate-800 p-3.5 text-[11px] space-y-2">
                          <div className="font-semibold text-slate-800 dark:text-slate-200">
                            Draft Email ({recruiterBrief.draft_outreach.requires_human_approval ? 'Human review required' : 'Draft'}):{' '}
                            <span className="text-indigo-600 dark:text-indigo-400">{recruiterBrief.draft_outreach.subject}</span>
                          </div>
                          <pre className="whitespace-pre-wrap text-slate-600 dark:text-slate-300 font-sans leading-relaxed">
                            {recruiterBrief.draft_outreach.body}
                          </pre>
                          <button
                            type="button"
                            onClick={() =>
                              queueEmailMut.mutate({
                                subject: recruiterBrief.draft_outreach.subject,
                                body: recruiterBrief.draft_outreach.body,
                                category: 'outreach',
                              })
                            }
                            disabled={queueEmailMut.isPending}
                            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-[11px] font-semibold"
                          >
                            <Send className="w-3 h-3" /> Queue in Comms Outbox
                          </button>
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}

              {leftTab === 'mobility' && (
                <div className="space-y-4 text-xs">
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      onClick={() => mobilityMut.mutate()}
                      disabled={!runId || mobilityMut.isPending}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white font-semibold"
                    >
                      <Compass className="w-3.5 h-3.5" />
                      {mobilityMut.isPending ? 'Analyzing...' : 'Transferable Skills (MobilityAgent)'}
                    </button>
                    <button
                      type="button"
                      onClick={() => feedbackMut.mutate()}
                      disabled={!runId || feedbackMut.isPending}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white font-semibold"
                    >
                      <Award className="w-3.5 h-3.5" />
                      {feedbackMut.isPending ? 'Coaching...' : 'Candidate Feedback'}
                    </button>
                    <button
                      type="button"
                      onClick={() => noticeMut.mutate()}
                      disabled={!runId || noticeMut.isPending}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 font-semibold"
                    >
                      <FileCheck2 className="w-3.5 h-3.5 text-indigo-500" />
                      {noticeMut.isPending ? 'Building...' : 'Right-to-Explanation'}
                    </button>
                  </div>

                  {mobilityData && (
                    <div className="rounded-xl border border-indigo-200 dark:border-indigo-800 bg-indigo-50/40 dark:bg-indigo-950/30 p-3.5 space-y-2">
                      <div className="font-bold text-indigo-950 dark:text-indigo-200 flex items-center justify-between">
                        <span>MobilityMatcherAgent</span>
                        {mobilityData.transferable_badge && (
                          <span className="px-2 py-0.5 rounded-full bg-emerald-100 text-emerald-800 text-[10px]">
                            Transferable Fit (+{Math.round(mobilityData.potential_uplift * 100)}%)
                          </span>
                        )}
                      </div>
                      <p className="text-slate-600 dark:text-slate-300">{mobilityData.summary}</p>
                      {(mobilityData.skill_bridges || []).map((b: any, idx: number) => (
                        <div key={idx} className="rounded-lg bg-white dark:bg-slate-900 border border-indigo-100 dark:border-indigo-900 p-2 text-[11px]">
                          <strong>{b.transferable_skill}</strong> &rarr; bridges gap <strong>{b.missing_requirement}</strong> ({b.rationale}, ~{b.estimated_ramp_weeks}w ramp)
                        </div>
                      ))}
                    </div>
                  )}

                  {feedbackData && (
                    <div className="rounded-xl border border-emerald-200 dark:border-emerald-800 bg-emerald-50/40 dark:bg-emerald-950/30 p-3.5 space-y-2">
                      <div className="font-bold text-emerald-900 dark:text-emerald-200">{feedbackData.headline}</div>
                      {(feedbackData.resume_improvements || []).map((tip: string, idx: number) => (
                        <div key={idx} className="text-[11px] text-slate-700 dark:text-slate-300">• {tip}</div>
                      ))}
                      {feedbackData.draft_feedback_email && (
                        <button
                          type="button"
                          onClick={() =>
                            queueEmailMut.mutate({
                              subject: feedbackData.draft_feedback_email.subject,
                              body: feedbackData.draft_feedback_email.body,
                              category: 'feedback',
                            })
                          }
                          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-emerald-600 hover:bg-emerald-700 text-white text-[11px] font-semibold"
                        >
                          <Send className="w-3 h-3" /> Queue Constructive Feedback Email
                        </button>
                      )}
                    </div>
                  )}

                  {noticeData && (
                    <div className="rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50 dark:bg-slate-900/60 p-3.5 space-y-2">
                      <div className="font-bold text-slate-900 dark:text-white">EU AI Act / NYC LL144 Transparency Notice</div>
                      <pre className="whitespace-pre-wrap text-[11px] font-mono text-slate-600 dark:text-slate-300 leading-relaxed">
                        {noticeData.notice_markdown}
                      </pre>
                    </div>
                  )}
                </div>
              )}

              {leftTab === 'scorecard' && (
                <div className="space-y-4 text-xs">
                  <div className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-3 bg-slate-50/50 dark:bg-slate-900/50">
                    <div className="font-bold text-slate-900 dark:text-white flex items-center gap-1.5">
                      <Star className="w-4 h-4 text-amber-500" /> Submit Human Interview Scorecard
                    </div>
                    <div className="grid grid-cols-2 gap-3">
                      <label className="block">
                        <span className="text-[11px] text-slate-500">Overall Rating (1–5)</span>
                        <select
                          value={scRating}
                          onChange={(e) => setScRating(Number(e.target.value))}
                          className="w-full mt-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-2.5 py-1.5 text-xs font-mono"
                        >
                          {[5, 4, 3, 2, 1].map((n) => (
                            <option key={n} value={n}>{n} / 5</option>
                          ))}
                        </select>
                      </label>
                      <label className="block">
                        <span className="text-[11px] text-slate-500">Recommendation</span>
                        <select
                          value={scRec}
                          onChange={(e) => setScRec(e.target.value)}
                          className="w-full mt-1 rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-2.5 py-1.5 text-xs"
                        >
                          <option value="strong_yes">Strong Yes</option>
                          <option value="yes">Yes</option>
                          <option value="mixed">Mixed</option>
                          <option value="no">No</option>
                        </select>
                      </label>
                    </div>
                    <textarea
                      rows={3}
                      placeholder="Interview notes & architecture observations..."
                      value={scNotes}
                      onChange={(e) => setScNotes(e.target.value)}
                      className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-950 px-3 py-2 text-xs outline-none focus:border-indigo-500"
                    />
                    <button
                      type="button"
                      onClick={() => scorecardMut.mutate()}
                      disabled={!runId || scorecardMut.isPending}
                      className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white font-semibold"
                    >
                      {scorecardMut.isPending ? 'Saving Scorecard...' : 'Save Interview Scorecard'}
                    </button>
                  </div>

                  <div className="space-y-2">
                    <div className="font-semibold text-slate-700 dark:text-slate-300">Recorded Scorecards ({scorecards?.length || 0})</div>
                    {(scorecards || []).map((sc: any) => (
                      <div key={sc.id} className="rounded-xl border border-slate-200 dark:border-slate-800 p-3 space-y-1">
                        <div className="flex justify-between font-semibold">
                          <span>{sc.interviewer}</span>
                          <span className="font-mono text-amber-500">{sc.overall_rating}/5 · {sc.recommendation}</span>
                        </div>
                        {sc.notes && <p className="text-[11px] text-slate-600 dark:text-slate-300">{sc.notes}</p>}
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Right Pane: Text Evidence OR Visual PDF BBox Overlay */}
          <div className="lg:col-span-6 p-4 sm:p-6 lg:overflow-y-auto bg-slate-50/70 dark:bg-[#0B0F17] space-y-4">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-500 dark:text-slate-400 flex items-center gap-1.5">
                <FileText className="w-4 h-4 text-indigo-500" /> Resume Evidence Viewer
              </h3>
              <div className="inline-flex rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#111827] p-0.5 text-[11px]">
                <button
                  type="button"
                  onClick={() => setViewerMode('text')}
                  className={`px-2.5 py-1 rounded-md font-semibold flex items-center gap-1 transition-colors ${
                    viewerMode === 'text' ? 'bg-indigo-600 text-white' : 'text-slate-600 dark:text-slate-400'
                  }`}
                >
                  <FileText className="w-3 h-3" /> Text Spans
                </button>
                <button
                  type="button"
                  onClick={() => setViewerMode('pdf')}
                  className={`px-2.5 py-1 rounded-md font-semibold flex items-center gap-1 transition-colors ${
                    viewerMode === 'pdf' ? 'bg-indigo-600 text-white' : 'text-slate-600 dark:text-slate-400'
                  }`}
                >
                  <ImageIcon className="w-3 h-3" /> Visual PDF
                </button>
              </div>
            </div>

            {candidate.quarantined_spans?.length > 0 && (
              <div className="rounded-xl bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 p-3 text-xs text-rose-800 dark:text-rose-300">
                <div className="font-bold flex items-center gap-1.5">
                  <ShieldAlert className="w-4 h-4" /> Quarantined Text (excluded from scoring &amp; LLM prompts)
                </div>
                {candidate.quarantined_spans.map((q: any, i: number) => (
                  <div key={i} className="text-[11px] mt-1 text-rose-700 dark:text-rose-300">
                    <span className="font-mono">[{q.reason}]</span> {q.text}
                  </div>
                ))}
              </div>
            )}

            {viewerMode === 'text' ? (
              <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-4 text-xs leading-relaxed text-slate-800 dark:text-slate-200 whitespace-pre-wrap font-mono">
                {segments.map((seg, i) =>
                  seg.highlight ? (
                    <mark
                      key={i}
                      title={seg.highlight.criterion}
                      className={`px-0.5 rounded ${
                        activeSpanId === seg.highlight.span_id
                          ? 'bg-indigo-600 text-white font-bold ring-2 ring-indigo-300'
                          : 'bg-amber-200/80 dark:bg-amber-500/30 text-slate-900 dark:text-amber-100'
                      }`}
                    >
                      {seg.text}
                    </mark>
                  ) : (
                    <span key={i}>{seg.text}</span>
                  )
                )}
              </div>
            ) : (
              <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-3">
                <div className="relative w-full overflow-hidden rounded-lg border border-slate-200 dark:border-slate-700 bg-white">
                  <img
                    src={getResumePageImageUrl(candidate.resume_id, 1)}
                    alt={`PDF Page 1 for ${candidate.display_name}`}
                    className="w-full h-auto block"
                    onError={(e) => {
                      ;(e.currentTarget as HTMLImageElement).style.display = 'none'
                    }}
                  />
                  {bboxSpans.map((sp, i) => {
                    const [x0, y0, x1, y1] = sp.bbox as number[]
                    const left = (x0 / pageDims.w) * 100
                    const top = (y0 / pageDims.h) * 100
                    const width = Math.max(2, ((x1 - x0) / pageDims.w) * 100)
                    const height = Math.max(1.2, ((y1 - y0) / pageDims.h) * 100)
                    const isAct = activeSpanId === sp.span_id
                    return (
                      <div
                        key={i}
                        title={sp.criterion}
                        style={{ left: `${left}%`, top: `${top}%`, width: `${width}%`, height: `${height}%` }}
                        className={`absolute pointer-events-none rounded-xs ${
                          isAct ? 'bg-indigo-600/35 ring-2 ring-indigo-600' : 'bg-emerald-400/25 border border-emerald-500/70'
                        }`}
                      />
                    )
                  })}
                </div>
                <p className="text-[11px] text-slate-400 mt-2">
                  Visual bounding-box overlays shown for PDF resumes (DOCX files use Text Spans view).
                </p>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}
