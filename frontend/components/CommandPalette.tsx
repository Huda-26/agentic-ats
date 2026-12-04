'use client'

import { useEffect, useState } from 'react'
import { useRouter } from 'next/navigation'
import { useQuery } from '@tanstack/react-query'
import { listJobsApi } from '@/lib/api'
import {
  Briefcase,
  CheckSquare,
  Cpu,
  Globe,
  Kanban,
  LayoutDashboard,
  Play,
  Search,
  ShieldCheck,
  Sparkles,
  Upload,
  Users,
  X,
} from 'lucide-react'

interface CommandPaletteProps {
  open: boolean
  onClose: () => void
}

const NAV_COMMANDS = [
  { label: 'Go to Dashboard', sub: 'Pipeline conversion & HITL action feed', href: '/dashboard', icon: LayoutDashboard },
  { label: 'Go to Jobs & Criteria', sub: 'Edit must-have groups, JD clarity & fairness audit', href: '/jobs', icon: Briefcase },
  { label: 'Go to Talent Pool & NL Search', sub: 'Ingest PDF/DOCX & run natural-language candidate search', href: '/upload', icon: Upload },
  { label: 'Go to Shortlist Workspace', sub: 'Ranked candidates, What-If simulator & AI copilots', href: '/shortlist', icon: Users },
  { label: 'Go to Pipeline Kanban Board', sub: 'Move candidates across interview stages & view scorecards', href: '/pipeline', icon: Kanban },
  { label: 'Go to Approvals & Comms Outbox', sub: 'Approve adverse calls & dispatch candidate outreach', href: '/approvals', icon: CheckSquare },
  { label: 'Go to Models & Evaluation', sub: 'Measured p95 latency, human QREL metrics & ablations', href: '/models', icon: Cpu },
  { label: 'Go to Audit Trail', sub: 'SHA-256 hash chain verification', href: '/audit', icon: ShieldCheck },
  { label: 'Open Public Candidate Portal', sub: 'Ephemeral resume readability check & fair jobs board', href: '/candidate-portal', icon: Globe },
]

export function CommandPalette({ open, onClose }: CommandPaletteProps) {
  const router = useRouter()
  const [query, setQuery] = useState('')

  const { data: jobs } = useQuery({
    queryKey: ['jobs'],
    queryFn: listJobsApi,
    enabled: open,
  })

  useEffect(() => {
    if (!open) setQuery('')
  }, [open])

  if (!open) return null

  const q = query.trim().toLowerCase()
  const matchedNav = NAV_COMMANDS.filter(
    (c) => !q || c.label.toLowerCase().includes(q) || c.sub.toLowerCase().includes(q)
  )
  const matchedJobs = (jobs || []).filter(
    (j: any) => !q || j.title.toLowerCase().includes(q) || j.id.toLowerCase().includes(q) || j.company.toLowerCase().includes(q)
  )

  const go = (href: string) => {
    onClose()
    router.push(href)
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-start justify-center pt-20 bg-slate-950/50 backdrop-blur-xs p-4"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Command palette"
    >
      <div
        className="w-full max-w-xl bg-white dark:bg-slate-900 rounded-2xl border border-slate-200 dark:border-slate-800 shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center px-4 py-3 border-b border-slate-200 dark:border-slate-800 gap-3">
          <Search className="w-4 h-4 text-indigo-500 shrink-0" />
          <input
            autoFocus
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Escape') onClose()
              if (e.key === 'Enter' && query.trim()) {
                go(`/upload?nl=${encodeURIComponent(query.trim())}`)
              }
            }}
            placeholder="Jump to workspace, role, or press Enter for NL Talent Search..."
            className="w-full bg-transparent text-sm text-slate-900 dark:text-slate-100 placeholder:text-slate-400 outline-none"
          />
          <button
            type="button"
            onClick={onClose}
            aria-label="Close command palette"
            className="p-1 rounded hover:bg-slate-100 dark:hover:bg-slate-800 text-slate-400"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="max-h-96 overflow-y-auto p-2 space-y-3">
          {query.trim() && (
            <button
              type="button"
              onClick={() => go(`/upload?nl=${encodeURIComponent(query.trim())}`)}
              className="w-full flex items-center justify-between px-3 py-2.5 rounded-xl bg-indigo-50/90 dark:bg-indigo-950/60 border border-indigo-200 dark:border-indigo-800 text-left hover:bg-indigo-100 dark:hover:bg-indigo-900/60 transition-colors"
            >
              <div className="flex items-center gap-2.5">
                <Sparkles className="w-4 h-4 text-indigo-600 dark:text-indigo-400 shrink-0" />
                <div>
                  <div className="text-xs font-semibold text-indigo-950 dark:text-indigo-100">
                    Ask TalentSearchAgent: &ldquo;{query.trim()}&rdquo;
                  </div>
                  <div className="text-[11px] text-indigo-600 dark:text-indigo-300">
                    Parse natural-language skills, years &amp; safety filters across all candidates
                  </div>
                </div>
              </div>
              <span className="font-mono text-[10px] font-bold text-indigo-600 dark:text-indigo-300">ENTER</span>
            </button>
          )}
          {matchedJobs.length > 0 && (
            <div>
              <div className="px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                Active Job Pipelines
              </div>
              {matchedJobs.slice(0, 4).map((j: any) => (
                <button
                  key={j.id}
                  type="button"
                  onClick={() => go(`/shortlist?job=${j.id}`)}
                  className="w-full flex items-center justify-between px-3 py-2 rounded-lg text-left hover:bg-indigo-50 dark:hover:bg-indigo-950/50 transition-colors"
                >
                  <div className="flex items-center gap-2.5">
                    <span className="font-mono text-[11px] font-semibold px-1.5 py-0.5 rounded bg-indigo-50 dark:bg-indigo-950 text-indigo-600 dark:text-indigo-300">
                      {j.id}
                    </span>
                    <div>
                      <div className="text-xs font-semibold text-slate-800 dark:text-slate-100">{j.title}</div>
                      <div className="text-[11px] text-slate-400">{j.company} · {j.location}</div>
                    </div>
                  </div>
                  <span className="inline-flex items-center gap-1 text-[11px] font-medium text-indigo-600 dark:text-indigo-400">
                    <Play className="w-3 h-3" /> Open Shortlist
                  </span>
                </button>
              ))}
            </div>
          )}

          <div>
            <div className="px-2.5 py-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">
              Workspaces
            </div>
            {matchedNav.map((item) => {
              const Icon = item.icon
              return (
                <button
                  key={item.href}
                  type="button"
                  onClick={() => go(item.href)}
                  className="w-full flex items-center gap-3 px-3 py-2 rounded-lg text-left hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
                >
                  <Icon className="w-4 h-4 text-slate-500 dark:text-slate-400 shrink-0" />
                  <div>
                    <div className="text-xs font-semibold text-slate-800 dark:text-slate-100">{item.label}</div>
                    <div className="text-[11px] text-slate-400">{item.sub}</div>
                  </div>
                </button>
              )
            })}
          </div>
        </div>
      </div>
    </div>
  )
}
