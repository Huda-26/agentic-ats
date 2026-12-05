'use client'

import { Suspense, useEffect, useState } from 'react'
import { useSearchParams } from 'next/navigation'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { AppShell } from '@/components/AppShell'
import {
  eraseResumeApi,
  getResumeDetailApi,
  getResumeIntelligenceApi,
  listResumesApi,
  searchResumesNlApi,
  uploadResumesApi,
} from '@/lib/api'
import { Button } from '@/components/ui/button'
import { AlertTriangle, Briefcase, Copy, Eye, EyeOff, FileText, ScanLine, Search, ShieldAlert, Sparkles, Trash2, Upload } from 'lucide-react'
import Link from 'next/link'

function TalentPoolContent() {
  const qc = useQueryClient()
  const searchParams = useSearchParams()
  const initialQuery = searchParams.get('q') || ''
  const initialNl = searchParams.get('nl') || ''

  const [rawPii, setRawPii] = useState(false)
  const [filterText, setFilterText] = useState(initialQuery)
  const [nlQuery, setNlQuery] = useState(initialNl)
  const [nlResult, setNlResult] = useState<any | null>(null)
  const [flagFilter, setFlagFilter] = useState<'all' | 'injection' | 'stuffed' | 'scanned'>('all')
  const [selectedResumeId, setSelectedResumeId] = useState<string | null>(null)
  const [uploadStatus, setUploadStatus] = useState<string | null>(null)
  const [uploadError, setUploadError] = useState<string | null>(null)

  const nlMut = useMutation({
    mutationFn: (q: string) => searchResumesNlApi(q, 25),
    onSuccess: (res) => {
      setNlResult(res)
      if (res.results?.[0]?.resume_id) setSelectedResumeId(res.results[0].resume_id)
    },
  })

  useEffect(() => {
    if (initialNl) {
      setNlQuery(initialNl)
      nlMut.mutate(initialNl)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialNl])

  const { data, isLoading, error } = useQuery({
    queryKey: ['resumes', rawPii],
    queryFn: () => listResumesApi(rawPii, 250),
  })

  const { data: detail } = useQuery({
    queryKey: ['resume-detail', selectedResumeId, rawPii],
    queryFn: () => getResumeDetailApi(selectedResumeId!, rawPii),
    enabled: Boolean(selectedResumeId),
  })

  const { data: intel } = useQuery({
    queryKey: ['resume-intel', selectedResumeId],
    queryFn: () => getResumeIntelligenceApi(selectedResumeId!),
    enabled: Boolean(selectedResumeId),
  })

  const uploadMut = useMutation({
    mutationFn: (files: File[]) => uploadResumesApi(files),
    onSuccess: (res) => {
      setUploadError(null)
      setUploadStatus(`Uploaded & parsed ${res.uploaded} file(s) with provenance.`)
      qc.invalidateQueries({ queryKey: ['resumes'] })
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] })
      if (res.resumes?.[0]?.id) {
        setSelectedResumeId(res.resumes[0].id)
      }
    },
    onError: (err: any) => {
      setUploadStatus(null)
      setUploadError(err?.response?.data?.detail || 'Upload failed')
    },
  })

  const eraseMut = useMutation({
    mutationFn: (id: string) => eraseResumeApi(id, 'Recruiter initiated GDPR erasure from Talent Pool'),
    onSuccess: () => {
      setSelectedResumeId(null)
      qc.invalidateQueries({ queryKey: ['resumes'] })
      qc.invalidateQueries({ queryKey: ['dashboard-summary'] })
      qc.invalidateQueries({ queryKey: ['audit'] })
    },
  })

  const resumes = (data?.resumes || []).filter((r) => {
    if (flagFilter === 'injection' && !r.has_injection) return false
    if (flagFilter === 'stuffed' && !r.keyword_stuffed) return false
    if (flagFilter === 'scanned' && !r.is_scanned) return false
    if (filterText.trim()) {
      const q = filterText.toLowerCase()
      return (
        r.id.toLowerCase().includes(q) ||
        r.filename.toLowerCase().includes(q) ||
        (r.display_name || '').toLowerCase().includes(q) ||
        (r.skills_evidenced || []).some((s: string) => s.toLowerCase().includes(q))
      )
    }
    return true
  })

  const handleFiles = (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return
    uploadMut.mutate(Array.from(fileList))
  }

  return (
    <AppShell>
      {/* Upload Dropzone Card */}
      <div className="bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5 mb-5">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-lg font-bold text-slate-900 dark:text-white font-heading">
              Ingestion &amp; Talent Pool{' '}
              <span className="font-mono text-indigo-600 dark:text-indigo-400 tabular-nums">({data?.total ?? 0})</span>
            </h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Upload PDF (single/two-column/scanned OCR) or DOCX. Hidden text &amp; prompt injections are quarantined automatically.
            </p>
          </div>
          <div className="flex items-center gap-2.5">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setRawPii(!rawPii)}
              className="text-xs"
            >
              {rawPii ? <EyeOff className="w-3.5 h-3.5 mr-1.5" /> : <Eye className="w-3.5 h-3.5 mr-1.5" />}
              {rawPii ? 'Mask PII' : 'Show Raw PII'}
            </Button>
            <label className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-semibold cursor-pointer transition-colors">
              <Upload className="w-3.5 h-3.5" />
              {uploadMut.isPending ? 'Parsing...' : 'Upload Resumes'}
              <input
                type="file"
                accept=".pdf,.docx"
                multiple
                onChange={(e) => handleFiles(e.target.files)}
                className="sr-only"
              />
            </label>
          </div>
        </div>

        {uploadStatus && (
          <div className="mt-3 rounded-lg bg-emerald-50 dark:bg-emerald-950/40 border border-emerald-200 dark:border-emerald-800 text-emerald-800 dark:text-emerald-300 text-xs px-3 py-2">
            {uploadStatus}
          </div>
        )}
        {uploadError && (
          <div role="alert" className="mt-3 rounded-lg bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 text-rose-700 dark:text-rose-300 text-xs px-3 py-2">
            {uploadError}
          </div>
        )}
      </div>

      {/* PeopleGPT-Style Natural Language Search Bar */}
      <div className="bg-white dark:bg-[#111827] rounded-xl border border-indigo-200/70 dark:border-indigo-900/70 p-4 mb-4 space-y-3">
        <form
          onSubmit={(e) => {
            e.preventDefault()
            if (nlQuery.trim()) nlMut.mutate(nlQuery.trim())
          }}
          className="flex flex-wrap items-center gap-2.5"
        >
          <div className="flex-1 min-w-0 w-full sm:min-w-[260px] flex items-center gap-2 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-900 px-3 py-2">
            <Sparkles className="w-4 h-4 text-indigo-600 dark:text-indigo-400 shrink-0" />
            <input
              type="text"
              value={nlQuery}
              onChange={(e) => setNlQuery(e.target.value)}
              placeholder='Natural-Language Search (e.g. "Python backend 2+ years Docker exclude stuffed")'
              className="w-full bg-transparent text-xs text-slate-900 dark:text-slate-100 placeholder:text-slate-400 outline-none"
            />
          </div>
          <Button type="submit" size="sm" disabled={!nlQuery.trim() || nlMut.isPending} className="text-xs">
            <Search className="w-3.5 h-3.5 mr-1.5" />
            {nlMut.isPending ? 'Searching...' : 'Ask TalentSearchAgent'}
          </Button>
          {nlResult && (
            <Button type="button" size="sm" variant="outline" onClick={() => setNlResult(null)} className="text-xs">
              Clear AI Search
            </Button>
          )}
        </form>

        {nlResult && (
          <div className="space-y-2.5 pt-2 border-t border-slate-100 dark:border-slate-800">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
              <div className="flex flex-wrap items-center gap-1.5">
                <span className="font-semibold text-indigo-700 dark:text-indigo-300">Parsed Filters:</span>
                {(nlResult.parsed_filters?.skills || []).map((s: string) => (
                  <span key={s} className="px-2 py-0.5 rounded bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 font-mono text-[11px]">
                    skill:{s}
                  </span>
                ))}
                {nlResult.parsed_filters?.min_years > 0 && (
                  <span className="px-2 py-0.5 rounded bg-emerald-50 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300 font-mono text-[11px]">
                    exp:{nlResult.parsed_filters.min_years}+ yrs
                  </span>
                )}
                {nlResult.parsed_filters?.exclude_stuffed && (
                  <span className="px-2 py-0.5 rounded bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 font-mono text-[11px]">
                    exclude:stuffed
                  </span>
                )}
              </div>
              <span className="font-mono text-[11px] text-slate-400">
                {nlResult.total_matches} match(es) · {nlResult.model_id_used}
              </span>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2">
              {(nlResult.results || []).slice(0, 6).map((hit: any) => (
                <button
                  key={hit.resume_id}
                  type="button"
                  onClick={() => setSelectedResumeId(hit.resume_id)}
                  className="text-left rounded-lg border border-slate-200 dark:border-slate-800 bg-slate-50/50 dark:bg-slate-900/50 p-2.5 hover:border-indigo-400 transition-colors"
                >
                  <div className="flex items-center justify-between text-xs font-semibold">
                    <span className="text-slate-900 dark:text-white">{hit.display_name}</span>
                    <span className="font-mono text-indigo-600 dark:text-indigo-400">{(hit.match_score * 100).toFixed(0)}%</span>
                  </div>
                  <div className="font-mono text-[10px] text-slate-400 mt-0.5">
                    {hit.years_experience}y · {(hit.matched_skills || []).join(', ') || 'semantic match'}
                  </div>
                  {hit.snippet && <p className="text-[11px] text-slate-600 dark:text-slate-300 truncate mt-1">{hit.snippet}</p>}
                </button>
              ))}
            </div>
          </div>
        )}
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <input
          type="text"
          placeholder="Filter by ID, filename, name, or skill..."
          value={filterText}
          onChange={(e) => setFilterText(e.target.value)}
          className="w-full sm:w-72 rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#111827] text-slate-900 dark:text-slate-100 px-3 py-1.5 text-xs outline-none focus:border-indigo-500"
        />
        <div className="inline-flex flex-wrap items-center rounded-lg border border-slate-200 dark:border-slate-800 bg-white dark:bg-[#111827] p-0.5 gap-0.5">
          {(['all', 'injection', 'stuffed', 'scanned'] as const).map((f) => (
            <button
              key={f}
              type="button"
              onClick={() => setFlagFilter(f)}
              className={`px-3 py-1 rounded-md text-xs font-medium capitalize transition-colors ${
                flagFilter === f
                  ? 'bg-indigo-600 text-white'
                  : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-white'
              }`}
            >
              {f === 'all' ? 'All resumes' : f}
            </button>
          ))}
        </div>
      </div>

      {isLoading ? (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 animate-pulse">
          <div className="lg:col-span-7 h-96 bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800" />
          <div className="lg:col-span-5 h-96 bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800" />
        </div>
      ) : error ? (
        <div role="alert" className="bg-white dark:bg-[#111827] rounded-xl border border-rose-200 dark:border-rose-800 p-6 text-sm text-rose-700 dark:text-rose-300">
          Failed to load resumes.
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
          {/* Table */}
          <div className="lg:col-span-7 bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 overflow-hidden">
            {resumes.length === 0 ? (
              <div className="p-8 text-center text-sm text-slate-500">
                No resumes match your filter. Upload a PDF/DOCX above or clear filters.
              </div>
            ) : (
              <div className="max-h-[600px] overflow-y-auto">
                <table className="w-full text-left text-xs border-collapse">
                  <thead className="bg-slate-50 dark:bg-slate-900/90 sticky top-0 border-b border-slate-200 dark:border-slate-800 text-slate-500 dark:text-slate-400">
                    <tr>
                      <th className="py-2.5 px-3 font-semibold">Candidate</th>
                      <th className="py-2.5 px-3 font-semibold">Format / Extractor</th>
                      <th className="py-2.5 px-3 font-semibold">Exp</th>
                      <th className="py-2.5 px-3 font-semibold">Safety Flags</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-100 dark:divide-slate-800/80">
                    {resumes.map((r) => (
                      <tr
                        key={r.id}
                        onClick={() => setSelectedResumeId(r.id)}
                        className={`cursor-pointer transition-colors hover:bg-indigo-50/40 dark:hover:bg-indigo-950/30 ${
                          selectedResumeId === r.id ? 'bg-indigo-50/70 dark:bg-indigo-950/50' : ''
                        }`}
                      >
                        <td className="py-2.5 px-3">
                          <div className="font-semibold text-slate-800 dark:text-slate-100">{r.display_name}</div>
                          <div className="font-mono text-[11px] text-slate-400">{r.id} · {r.filename}</div>
                        </td>
                        <td className="py-2.5 px-3 text-slate-600 dark:text-slate-300">
                          <div className="font-mono text-[11px]">{r.file_format}</div>
                          <div className="text-[11px] text-slate-400">{r.extractor_used}</div>
                        </td>
                        <td className="py-2.5 px-3 font-mono tabular-nums text-slate-700 dark:text-slate-300">{r.years_experience}y</td>
                        <td className="py-2.5 px-3">
                          <div className="flex flex-wrap gap-1">
                            {r.is_scanned && (
                              <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 font-semibold text-[11px]">
                                <ScanLine className="w-3 h-3" /> OCR
                              </span>
                            )}
                            {r.has_injection && (
                              <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-rose-50 dark:bg-rose-950/60 text-rose-700 dark:text-rose-300 font-semibold text-[11px]">
                                <ShieldAlert className="w-3 h-3" /> Injection
                              </span>
                            )}
                            {r.keyword_stuffed && (
                              <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded bg-amber-50 dark:bg-amber-950/60 text-amber-700 dark:text-amber-300 font-semibold text-[11px]">
                                <AlertTriangle className="w-3 h-3" /> Stuffed
                              </span>
                            )}
                            {!r.has_injection && !r.keyword_stuffed && !r.is_scanned && (
                              <span className="text-emerald-600 dark:text-emerald-400 text-[11px] font-medium">Clean</span>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          {/* Provenance & Quarantine Panel */}
          <div className="lg:col-span-5 bg-white dark:bg-[#111827] rounded-xl border border-slate-200 dark:border-slate-800 p-5">
            {!detail ? (
              <div className="h-full flex flex-col items-center justify-center text-center py-12 text-slate-400">
                <FileText className="w-10 h-10 mb-2 text-indigo-400/60" />
                <div className="text-sm font-medium text-slate-600 dark:text-slate-300">
                  Select a candidate to inspect parse provenance
                </div>
                <p className="text-xs mt-1 text-slate-500 dark:text-slate-400">
                  View evidenced vs listed skills, quarantined injection spans, duplicates, and reverse-matched roles.
                </p>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="flex items-start justify-between gap-2 border-b border-slate-100 dark:border-slate-800 pb-3">
                  <div>
                    <div className="font-mono text-xs text-indigo-600 dark:text-indigo-400">
                      {detail.id} · {detail.file_format} ({detail.extractor_used})
                    </div>
                    <h2 className="text-base font-bold text-slate-900 dark:text-white font-heading">{detail.display_name}</h2>
                    <div className="text-xs text-slate-500 dark:text-slate-400">
                      {detail.email} · {detail.phone} · {detail.location || 'Unknown'}
                    </div>
                  </div>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => eraseMut.mutate(detail.id)}
                    disabled={eraseMut.isPending}
                    className="text-rose-600 dark:text-rose-400 border-rose-200 dark:border-rose-800 hover:bg-rose-50 dark:hover:bg-rose-950/40 text-xs"
                  >
                    <Trash2 className="w-3.5 h-3.5 mr-1" /> Erase
                  </Button>
                </div>

                {detail.quarantined_spans?.length > 0 && (
                  <div className="rounded-xl bg-rose-50 dark:bg-rose-950/40 border border-rose-200 dark:border-rose-800 p-3">
                    <div className="text-xs font-bold text-rose-800 dark:text-rose-300 flex items-center gap-1.5 mb-1">
                      <ShieldAlert className="w-4 h-4" /> Quarantined Prompt Injection ({detail.quarantined_spans.length})
                    </div>
                    {detail.quarantined_spans.map((q: any, idx: number) => (
                      <div key={idx} className="text-[11px] text-rose-700 dark:text-rose-300 mt-1">
                        <span className="font-mono font-semibold">[{q.reason}{q.hidden ? ', hidden' : ''}]</span> {q.text}
                      </div>
                    ))}
                  </div>
                )}

                {intel?.potential_duplicates?.length > 0 && (
                  <div className="rounded-xl bg-amber-50 dark:bg-amber-950/40 border border-amber-200 dark:border-amber-800 p-3">
                    <div className="text-xs font-bold text-amber-900 dark:text-amber-300 flex items-center gap-1.5 mb-1">
                      <Copy className="w-3.5 h-3.5" /> Potential Re-Applicant / Duplicate ({intel.potential_duplicates.length})
                    </div>
                    {intel.potential_duplicates.map((d: any) => (
                      <div key={d.resume_id} className="text-[11px] text-amber-800 dark:text-amber-300">
                        Matches <strong className="font-mono">{d.resume_id}</strong> ({d.filename}) —{' '}
                        <span className="font-mono">{(d.similarity * 100).toFixed(0)}%</span> ({d.reasons.join(', ')})
                      </div>
                    ))}
                  </div>
                )}

                {intel?.best_fit_jobs?.length > 0 && (
                  <div className="rounded-xl bg-indigo-50/70 dark:bg-indigo-950/40 border border-indigo-200 dark:border-indigo-800 p-3 space-y-1.5">
                    <div className="text-xs font-bold text-indigo-950 dark:text-indigo-200 flex items-center gap-1.5">
                      <Briefcase className="w-3.5 h-3.5 text-indigo-600 dark:text-indigo-400" /> Best-Fit Open Roles (Reverse Match)
                    </div>
                    {intel.best_fit_jobs.map((jm: any) => (
                      <div
                        key={jm.job_id}
                        className="flex items-center justify-between text-[11px] bg-white dark:bg-slate-900 rounded-lg px-2.5 py-1.5 border border-indigo-100 dark:border-indigo-900"
                      >
                        <Link
                          href={`/jobs?selected=${jm.job_id}`}
                          className="font-semibold text-slate-800 dark:text-slate-100 hover:text-indigo-600 dark:hover:text-indigo-400 truncate pr-2"
                        >
                          {jm.job_id} · {jm.title}
                        </Link>
                        <span className="font-mono font-bold text-emerald-600 dark:text-emerald-400 tabular-nums shrink-0">
                          {(jm.fit_score * 100).toFixed(0)}% fit ({(jm.must_have_coverage * 100).toFixed(0)}% must)
                        </span>
                      </div>
                    ))}
                  </div>
                )}

                <div>
                  <div className="text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5">
                    Evidenced Skills ({detail.skills_evidenced?.length || 0})
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {(detail.skills_evidenced || []).map((s: string) => (
                      <span
                        key={s}
                        className="px-2 py-0.5 rounded-md bg-emerald-50 dark:bg-emerald-950/50 text-emerald-800 dark:text-emerald-300 border border-emerald-200/70 dark:border-emerald-800/70 text-[11px] font-medium"
                      >
                        {s}
                      </span>
                    ))}
                  </div>
                </div>

                <div>
                  <div className="text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5">
                    Listed-Section Skills ({detail.skills_listed?.length || 0})
                  </div>
                  <div className="flex flex-wrap gap-1">
                    {(detail.skills_listed || []).map((s: string) => (
                      <span key={s} className="px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300 text-[11px]">
                        {s}
                      </span>
                    ))}
                  </div>
                </div>

                <div>
                  <div className="text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5">
                    Sanitized Clean Text ({rawPii ? 'Raw PII' : 'PII Masked'})
                  </div>
                  <pre className="whitespace-pre-wrap text-[11px] text-slate-700 dark:text-slate-300 bg-slate-50 dark:bg-slate-900/60 border border-slate-200 dark:border-slate-800 rounded-xl p-3 max-h-64 overflow-y-auto font-mono">
                    {detail.text}
                  </pre>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </AppShell>
  )
}

export default function UploadPage() {
  return (
    <Suspense fallback={<div className="p-8 text-sm text-slate-500">Loading talent pool...</div>}>
      <TalentPoolContent />
    </Suspense>
  )
}
