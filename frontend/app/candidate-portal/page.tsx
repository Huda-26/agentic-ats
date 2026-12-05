'use client'

import Link from 'next/link'
import { useState } from 'react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { listPublicJobsApi, publicReadabilityCheckApi } from '@/lib/api'
import { Briefcase, CheckCircle2, FileSearch, Globe, Lock, ShieldCheck, Sparkles, Upload } from 'lucide-react'

export default function CandidatePortalPage() {
  const [report, setReport] = useState<any | null>(null)
  const [errMsg, setErrMsg] = useState<string | null>(null)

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
              </div>
            ))}
          </div>
        </section>
      </main>
    </div>
  )
}
