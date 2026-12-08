'use client'

import Link from 'next/link'
import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import {
  listPublicJobsApi,
  publicApplicationStatusApi,
  publicApplyJobApi,
  publicReadabilityCheckApi,
} from '@/lib/api'
import { Briefcase, CheckCircle2, FileSearch, Globe, Lock, Search, Send, ShieldCheck, Sparkles, Upload, X } from 'lucide-react'

export default function CandidatePortalPage() {
  const [report, setReport] = useState<any | null>(null)
  const [errMsg, setErrMsg] = useState<string | null>(null)
  const [applyJob, setApplyJob] = useState<any | null>(null)
  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [applyFile, setApplyFile] = useState<File | null>(null)
  const [applySuccess, setApplySuccess] = useState<any | null>(null)
  const [trackId, setTrackId] = useState('')
  const [trackStatus, setTrackStatus] = useState<any | null>(null)
  const [trackError, setTrackError] = useState<string | null>(null)

  const { data: openJobs } = useQuery({
    queryKey: ['public-jobs'],
    queryFn: listPublicJobsApi,
  })

  const checkMut = useMutation({
    mutationFn: (f: File) => publicReadabilityCheckApi(f),
    onSuccess: (res) => {
      setErrMsg(null)
      setReport(res)
    },
    onError: (err: any) => {
      setErrMsg(err?.response?.data?.detail || 'Could not inspect resume file')
    },
  })

  const applyMut = useMutation({
    mutationFn: () => {
      if (!applyJob || !applyFile) throw new Error('Select a role and resume file')
      return publicApplyJobApi({
        job_id: applyJob.id,
        full_name: fullName,
        email,
        file: applyFile,
      })
    },
    onSuccess: (res) => {
      setErrMsg(null)
      setApplySuccess(res)
      setTrackId(res.resume_id)
      setApplyJob(null)
      setApplyFile(null)
    },
    onError: (err: any) => {
      setErrMsg(err?.response?.data?.detail || err?.message || 'Application submission failed')
    },
  })

  const trackMut = useMutation({
    mutationFn: (rid: string) => publicApplicationStatusApi(rid.trim()),
    onSuccess: (res) => {
      setTrackError(null)
      setTrackStatus(res)
    },
    onError: (err: any) => {
      setTrackStatus(null)
      setTrackError(err?.response?.data?.detail || 'Application reference not found')
    },
  })

  return (
    <div className="min-h-screen bg-[#F8FAFC] dark:bg-[#0B0F17] text-slate-900 dark:text-slate-100">
      {/* Top Bar */}
      <header className="h-14 bg-white/90 dark:bg-[#111827]/90 backdrop-blur-md border-b border-slate-200 dark:border-slate-800 px-4 sm:px-6 flex items-center justify-between gap-2 sticky top-0 z-20">
        <div className="flex items-center gap-2.5">
          <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-indigo-600 to-emerald-500 flex items-center justify-center text-white">
            <Globe className="w-4 h-4" />
          </div>
          <div>
            <div className="text-sm font-bold font-heading leading-none">TalentOS Public Candidate Portal</div>
            <div className="text-[10px] text-slate-400">Ephemeral Resume Readability Audit &amp; Transparent Roles</div>
          </div>
        </div>
        <div className="flex items-center gap-3 text-xs">
          <Link
            href="/dashboard"
            className="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-800 font-medium"
          >
            Recruiter Console &rarr;
          </Link>
        </div>
      </header>

      <main className="max-w-6xl mx-auto p-3 sm:p-6 space-y-6">
        {/* Hero */}
        <section className="rounded-2xl bg-gradient-to-r from-indigo-600 to-emerald-600 p-4 sm:p-6 text-white shadow-sm">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="max-w-2xl space-y-1.5">
              <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-white/15 text-[11px] font-semibold">
                <Lock className="w-3 h-3" /> Privacy-First Ephemeral Check — Not Saved to Employer Database
              </div>
              <h1 className="text-xl sm:text-2xl font-bold font-heading">Free ATS Readability &amp; Career Match Pre-Check</h1>
              <p className="text-xs text-indigo-100 leading-relaxed">
                See exactly what an automated ATS extracts from your PDF or DOCX before applying. Detect OCR quality issues,
                listed-without-evidence skill gaps, and discover public open roles matched to your experience.
              </p>
            </div>
            <label className="inline-flex items-center gap-2 px-4 py-2.5 rounded-xl bg-white text-indigo-700 text-xs font-bold cursor-pointer hover:bg-indigo-50 transition-colors shadow-sm">
              <Upload className="w-4 h-4" />
              {checkMut.isPending ? 'Inspecting Resume...' : 'Upload PDF / DOCX to Check'}
              <input
                type="file"
                accept=".pdf,.docx"
                onChange={(e) => {
                  const f = e.target.files?.[0]
                  if (f) checkMut.mutate(f)
                }}
                className="sr-only"
              />
            </label>
          </div>
          {errMsg && (
            <div role="alert" className="mt-3 rounded-lg bg-rose-900/60 border border-rose-300/40 px-3 py-2 text-xs text-white">
              {errMsg}
            </div>
          )}
        </section>

        {/* Readability Report */}
        {report && (
          <section className="grid grid-cols-1 lg:grid-cols-12 gap-5">
            <div className="lg:col-span-7 bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4">
              <div className="flex items-center justify-between border-b border-slate-100 dark:border-slate-800 pb-3">
                <div>
                  <div className="text-xs font-semibold text-indigo-600 dark:text-indigo-400 flex items-center gap-1.5">
                    <FileSearch className="w-4 h-4" /> ResumeReadabilityAgent Report
                  </div>
                  <h2 className="text-base font-bold font-heading mt-0.5">{report.filename}</h2>
                  <p className="font-mono text-[11px] text-slate-400">
                    Format: {report.file_format} · Extractor: {report.extractor_used} · OCR Conf: {Math.round(report.ocr_confidence * 100)}% · Stored: {String(report.stored)}
                  </p>
                </div>
                <div className="text-right">
                  <div className="font-mono text-2xl font-bold text-emerald-600 dark:text-emerald-400 tabular-nums">
                    {report.readability_score}/100
                  </div>
                  <div className="text-[11px] text-slate-400">ATS Readability</div>
                </div>
              </div>

              <div className="space-y-2">
                <div className="text-xs font-semibold text-slate-700 dark:text-slate-300">Actionable Recommendations</div>
                {(report.recommendations || []).map((rec: string, i: number) => (
                  <div key={i} className="rounded-lg bg-indigo-50/70 dark:bg-indigo-950/40 border border-indigo-200 dark:border-indigo-800 p-3 text-xs text-slate-700 dark:text-slate-200 flex items-start gap-2">
                    <Sparkles className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400 shrink-0 mt-0.5" />
                    <span>{rec}</span>
                  </div>
                ))}
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                <div>
                  <div className="text-xs font-semibold text-emerald-700 dark:text-emerald-400 mb-1.5">
                    Evidenced in Experience ({report.skills_evidenced?.length || 0})
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {(report.skills_evidenced || []).map((s: string) => (
                      <span key={s} className="px-2 py-0.5 rounded bg-emerald-50 dark:bg-emerald-950/60 text-emerald-800 dark:text-emerald-300 text-[11px] font-medium">
                        {s}
                      </span>
                    ))}
                  </div>
                </div>
                <div>
                  <div className="text-xs font-semibold text-amber-700 dark:text-amber-400 mb-1.5">
                    Listed-Only (Add Bullet Evidence) ({report.skills_listed_only?.length || 0})
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {(report.skills_listed_only || []).map((s: string) => (
                      <span key={s} className="px-2 py-0.5 rounded bg-amber-50 dark:bg-amber-950/60 text-amber-800 dark:text-amber-300 text-[11px]">
                        {s}
                      </span>
                    ))}
                  </div>
                </div>
              </div>
            </div>

            <div className="lg:col-span-5 bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4">
              <h3 className="text-sm font-bold font-heading flex items-center gap-1.5">
                <Briefcase className="w-4 h-4 text-indigo-600 dark:text-indigo-400" /> Best-Fit Public Roles
              </h3>
              <div className="space-y-2">
                {(report.best_fit_jobs || []).map((j: any) => (
                  <div key={j.job_id} className="rounded-xl border border-slate-200 dark:border-slate-800 p-3 space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-slate-900 dark:text-white">{j.title}</span>
                      <span className="font-mono text-xs font-bold text-emerald-600 dark:text-emerald-400 tabular-nums">
                        {(j.fit_score * 100).toFixed(0)}% fit
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-500">{j.company} · {j.location}</div>
                    {j.missing_must_haves?.length > 0 && (
                      <div className="text-[10px] text-amber-600 dark:text-amber-400">
                        Missing: {j.missing_must_haves.join(', ')}
                      </div>
                    )}
                  </div>
                ))}
              </div>
              <div>
                <div className="text-xs font-semibold text-slate-500 mb-1">Parsed Clean Preview (PII Masked)</div>
                <pre className="whitespace-pre-wrap text-[11px] font-mono bg-slate-50 dark:bg-slate-900 border border-slate-200 dark:border-slate-800 rounded-lg p-3 max-h-44 overflow-y-auto text-slate-600 dark:text-slate-300">
                  {report.extracted_preview}
                </pre>
              </div>
            </div>
          </section>
        )}

        {/* Application Confirmation & Status Tracker */}
        {applySuccess && (
          <section role="status" className="rounded-xl bg-emerald-50 dark:bg-emerald-950/30 border border-emerald-200 dark:border-emerald-800 p-4 text-xs space-y-1.5">
            <div className="font-bold text-emerald-800 dark:text-emerald-300 flex items-center gap-1.5">
              <CheckCircle2 className="w-4 h-4" /> Application Submitted for {applySuccess.job_title} ({applySuccess.job_id})
            </div>
            <p className="text-slate-700 dark:text-slate-200">
              Tracking Reference ID: <code className="font-mono font-bold px-1.5 py-0.5 rounded bg-white dark:bg-slate-900 border border-emerald-200 dark:border-emerald-800">{applySuccess.resume_id}</code> ·
              Stage: <strong className="uppercase">{applySuccess.stage}</strong> · Readability Score: <strong className="font-mono">{applySuccess.readability_score}/100</strong>
            </p>
            <p className="text-[11px] text-slate-500 dark:text-slate-400">{applySuccess.transparency_summary}</p>
          </section>
        )}

        <section className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-4 sm:p-5 space-y-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-sm font-bold font-heading flex items-center gap-1.5">
                <Search className="w-4 h-4 text-indigo-600 dark:text-indigo-400" /> Track Application Status
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Enter your Application Reference ID (e.g., <code className="font-mono">R_APP_...</code> or <code className="font-mono">R001</code>) to inspect current pipeline stage.
              </p>
            </div>
            <form
              onSubmit={(e) => {
                e.preventDefault()
                if (trackId.trim()) trackMut.mutate(trackId)
              }}
              className="flex items-center gap-2 w-full sm:w-auto"
            >
              <input
                type="text"
                value={trackId}
                onChange={(e) => setTrackId(e.target.value)}
                placeholder="Enter Reference ID..."
                aria-label="Application Reference ID"
                className="flex-1 sm:w-52 rounded-lg border border-slate-300 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 px-3 py-1.5 text-xs font-mono outline-none focus:border-indigo-500"
              />
              <button
                type="submit"
                disabled={trackMut.isPending || !trackId.trim()}
                className="px-3 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold disabled:opacity-50"
              >
                {trackMut.isPending ? 'Checking...' : 'Check Status'}
              </button>
            </form>
          </div>
          {trackError && <div className="text-xs text-rose-600 dark:text-rose-400">{trackError}</div>}
          {trackStatus && (
            <div className="rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-900/50 p-3 text-xs space-y-2">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="font-mono font-bold text-slate-800 dark:text-slate-100">{trackStatus.resume_id}</span>
                <span className="text-[11px] text-emerald-700 dark:text-emerald-400 font-medium">{trackStatus.human_oversight}</span>
              </div>
              {trackStatus.applications?.length ? (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
                  {trackStatus.applications.map((appItem: any) => (
                    <div key={appItem.application_id} className="rounded-lg bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-800 p-2.5 flex items-center justify-between">
                      <div>
                        <div className="font-semibold text-slate-900 dark:text-white">{appItem.job_title}</div>
                        <div className="text-[11px] text-slate-400">{appItem.company} · {appItem.job_id}</div>
                      </div>
                      <span className="px-2 py-0.5 rounded-full bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 font-mono text-[11px] font-semibold">
                        {appItem.stage}
                      </span>
                    </div>
                  ))}
                </div>
              ) : (
                <div className="text-slate-500">Resume ingested; awaiting role assignment.</div>
              )}
            </div>
          )}
        </section>

        {/* Transparent Open Roles Directory */}
        <section className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-bold font-heading flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-emerald-600" /> Transparent Open Roles Directory
              </h2>
              <p className="text-xs text-slate-500 dark:text-slate-400">
                Every role publishes explicit must-have criteria, human-in-the-loop review guarantee, and zero hidden screening rules.
              </p>
            </div>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3.5">
            {(openJobs || []).map((j) => (
              <div key={j.id} className="rounded-xl border border-slate-200 dark:border-slate-800 p-4 space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[11px] font-bold text-indigo-600 dark:text-indigo-400">{j.id}</span>
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 text-[10px] font-semibold">
                    <CheckCircle2 className="w-3 h-3" /> HITL Verified
                  </span>
                </div>
                <div>
                  <h3 className="text-sm font-bold text-slate-900 dark:text-white">{j.title}</h3>
                  <p className="text-xs text-slate-500">{j.company} · {j.location} · {j.min_years}+ yrs</p>
                </div>
                <div className="flex flex-wrap gap-1">
                  {(j.must_have_groups || []).map((g: string[], idx: number) => (
                    <span key={idx} className="px-2 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-[10px] text-slate-700 dark:text-slate-300">
                      {g.join(' / ')}
                    </span>
                  ))}
                </div>
                <div className="pt-2 border-t border-slate-100 dark:border-slate-800 flex items-center justify-between">
                  <span className="text-[11px] text-slate-400">{j.openings} opening(s) · {j.deadline}</span>
                  <button
                    type="button"
                    onClick={() => setApplyJob(j)}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-[11px] font-semibold transition-colors"
                  >
                    <Send className="w-3 h-3" /> Apply Now
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>

        {/* Apply Now Modal */}
        {applyJob && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 backdrop-blur-sm p-4" role="dialog" aria-modal="true" aria-label={`Apply to ${applyJob.title}`}>
            <div className="w-full max-w-md bg-white dark:bg-[#111827] rounded-2xl border border-slate-200 dark:border-slate-800 shadow-2xl overflow-hidden">
              <div className="px-5 py-3.5 border-b border-slate-200 dark:border-slate-800 flex items-center justify-between bg-slate-50 dark:bg-slate-900">
                <div>
                  <h3 className="text-sm font-bold text-slate-900 dark:text-white font-heading">Apply: {applyJob.title}</h3>
                  <p className="text-[11px] text-slate-400">{applyJob.company} · {applyJob.location}</p>
                </div>
                <button type="button" onClick={() => setApplyJob(null)} className="p-1 rounded-lg text-slate-500 hover:bg-slate-200 dark:hover:bg-slate-800">
                  <X className="w-4 h-4" />
                </button>
              </div>
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  applyMut.mutate()
                }}
                className="p-5 space-y-3 text-xs"
              >
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-300 mb-1">Full Name</label>
                  <input
                    required
                    type="text"
                    value={fullName}
                    onChange={(e) => setFullName(e.target.value)}
                    placeholder="e.g., Ayesha Siddiqui"
                    className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-xs outline-none focus:border-indigo-500"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-300 mb-1">Email Address</label>
                  <input
                    required
                    type="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="ayesha@example.com"
                    className="w-full rounded-lg border border-slate-300 dark:border-slate-700 bg-white dark:bg-slate-900 px-3 py-2 text-xs outline-none focus:border-indigo-500"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-semibold text-slate-600 dark:text-slate-300 mb-1">Resume (PDF or DOCX)</label>
                  <input
                    required
                    type="file"
                    accept=".pdf,.docx"
                    onChange={(e) => setApplyFile(e.target.files?.[0] || null)}
                    className="w-full text-xs file:mr-3 file:py-1.5 file:px-3 file:rounded-lg file:border-0 file:bg-indigo-50 file:text-indigo-700 file:font-semibold"
                  />
                </div>
                <div className="pt-2 flex justify-end gap-2">
                  <button
                    type="button"
                    onClick={() => setApplyJob(null)}
                    className="px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-xs font-medium"
                  >
                    Cancel
                  </button>
                  <button
                    type="submit"
                    disabled={applyMut.isPending || !applyFile}
                    className="px-4 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold disabled:opacity-50"
                  >
                    {applyMut.isPending ? 'Submitting...' : 'Submit Application'}
                  </button>
                </div>
              </form>
            </div>
          </div>
        )}
      </main>
    </div>
  )
}
