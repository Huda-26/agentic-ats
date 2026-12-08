'use client'

import Link from 'next/link'
import { usePathname, useRouter } from 'next/navigation'
import { ReactNode, useEffect, useState } from 'react'
import {
  Bell,
  Briefcase,
  CheckSquare,
  Command,
  Cpu,
  Globe,
  Kanban,
  LayoutDashboard,
  LogOut,
  Menu,
  Moon,
  Search,
  ShieldCheck,
  Sparkles,
  Sun,
  Upload,
  Users,
  X,
} from 'lucide-react'
import { useAuthStore } from '@/lib/authStore'
import { cn } from '@/lib/utils'
import { useQuery } from '@tanstack/react-query'
import { listApprovalsApi } from '@/lib/api'
import { CommandPalette } from './CommandPalette'

const NAV_ITEMS = [
  { name: 'Overview', href: '/dashboard', icon: LayoutDashboard },
  { name: 'Jobs & Criteria', href: '/jobs', icon: Briefcase },
  { name: 'Talent Pool', href: '/upload', icon: Upload },
  { name: 'Shortlist', href: '/shortlist', icon: Users },
  { name: 'Pipeline Board', href: '/pipeline', icon: Kanban },
  { name: 'Approvals & Outbox', href: '/approvals', icon: CheckSquare },
  { name: 'Models & Eval', href: '/models', icon: Cpu },
  { name: 'Audit Chain', href: '/audit', icon: ShieldCheck },
  { name: 'Public Portal', href: '/candidate-portal', icon: Globe },
]

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname()
  const router = useRouter()
  const { user, hydrated, hydrate, logout } = useAuthStore()
  const [cmdOpen, setCmdOpen] = useState(false)
  const [mobileNavOpen, setMobileNavOpen] = useState(false)
  const [dark, setDark] = useState(false)

  useEffect(() => {
    if (!hydrated) hydrate()
  }, [hydrated, hydrate])

  useEffect(() => {
    if (hydrated && !user) router.replace('/login')
  }, [hydrated, user, router])

  useEffect(() => {
    setMobileNavOpen(false)
  }, [pathname])

  useEffect(() => {
    const saved = typeof window !== 'undefined' ? localStorage.getItem('ats_theme') : null
    if (saved === 'dark') {
      document.documentElement.classList.add('dark')
      setDark(true)
    }
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 'k') {
        e.preventDefault()
        setCmdOpen((v) => !v)
      }
      if (e.key === 'Escape') {
        setMobileNavOpen(false)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  const toggleTheme = () => {
    const next = !dark
    setDark(next)
    document.documentElement.classList.toggle('dark', next)
    localStorage.setItem('ats_theme', next ? 'dark' : 'light')
  }

  const { data: pendingApprovals } = useQuery({
    queryKey: ['approvals', 'pending_approval'],
    queryFn: () => listApprovalsApi('pending_approval'),
    enabled: Boolean(user),
  })

  if (!hydrated || !user) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-[#F8FAFC] dark:bg-[#0B0F17]">
        <div className="flex items-center gap-2.5 text-sm text-slate-500 font-medium">
          <Sparkles className="w-4 h-4 text-indigo-600 animate-pulse" />
          Initializing TalentOS Agentic ATS...
        </div>
      </div>
    )
  }

  const pendingCount = pendingApprovals?.length ?? 0

  const renderSidebarBody = (onCloseMobile?: () => void) => (
    <>
      <div>
        <div className="h-14 px-4 flex items-center justify-between border-b border-slate-200 dark:border-slate-800">
          <div className="flex items-center gap-2.5">
            <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-indigo-600 to-emerald-500 flex items-center justify-center text-white shadow-sm">
              <Sparkles className="w-4 h-4" />
            </div>
            <div className="leading-none">
              <div className="text-sm font-bold tracking-tight font-heading text-slate-900 dark:text-white">
                TalentOS
              </div>
              <div className="text-[10px] font-medium text-slate-400">Agentic ATS</div>
            </div>
          </div>
          {onCloseMobile && (
            <button
              type="button"
              onClick={onCloseMobile}
              aria-label="Close navigation menu"
              className="p-1.5 rounded-lg text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800 lg:hidden"
            >
              <X className="w-4 h-4" />
            </button>
          )}
        </div>

        <div className="p-3">
          <button
            type="button"
            onClick={() => {
              onCloseMobile?.()
              setCmdOpen(true)
            }}
            className="w-full flex items-center justify-between px-3 py-1.5 rounded-lg bg-slate-100 dark:bg-slate-800/80 border border-slate-200 dark:border-slate-700 text-xs text-slate-500 dark:text-slate-400 hover:border-indigo-300 dark:hover:border-indigo-700 transition-colors mb-3"
          >
            <span className="flex items-center gap-1.5">
              <Search className="w-3.5 h-3.5" /> Quick jump...
            </span>
            <kbd className="font-mono text-[10px] px-1.5 py-0.5 rounded bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700 text-slate-400">
              ⌘K
            </kbd>
          </button>

          <nav aria-label="Primary sections" className="space-y-0.5">
            {NAV_ITEMS.map((item) => {
              const Icon = item.icon
              const active = pathname === item.href || pathname.startsWith(item.href + '/')
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  onClick={onCloseMobile}
                  className={cn(
                    'flex items-center justify-between px-3 py-2 rounded-lg text-[13px] font-medium transition-colors',
                    active
                      ? 'bg-indigo-50 dark:bg-indigo-950/60 text-indigo-700 dark:text-indigo-300 font-semibold'
                      : 'text-slate-600 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800/60 hover:text-slate-900 dark:hover:text-slate-100'
                  )}
                >
                  <span className="flex items-center gap-2.5">
                    <Icon className={cn('w-4 h-4', active ? 'text-indigo-600 dark:text-indigo-400' : 'text-slate-400')} />
                    {item.name}
                  </span>
                  {item.href === '/approvals' && pendingCount > 0 && (
                    <span className="font-mono text-[10px] font-bold px-1.5 py-0.5 rounded-full bg-amber-100 dark:bg-amber-950 text-amber-700 dark:text-amber-300">
                      {pendingCount}
                    </span>
                  )}
                </Link>
              )
            })}
          </nav>
        </div>
      </div>

      {/* Bottom User & Status Footer */}
      <div className="p-3 border-t border-slate-200 dark:border-slate-800 space-y-2">
        <div className="flex items-center justify-between px-2 py-1.5 rounded-lg bg-emerald-50/70 dark:bg-emerald-950/30 border border-emerald-200/70 dark:border-emerald-900/60 text-[11px]">
          <span className="flex items-center gap-1.5 font-medium text-emerald-800 dark:text-emerald-300">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-500 animate-pulse" />
            6 LangGraph Agents
          </span>
          <span className="font-mono text-[10px] text-emerald-700 dark:text-emerald-400">LOCAL</span>
        </div>

        <div className="flex items-center justify-between gap-2 px-1">
          <div className="flex items-center gap-2 min-w-0">
            <div className="w-7 h-7 rounded-full bg-indigo-600 text-white flex items-center justify-center text-[11px] font-bold uppercase shrink-0">
              {user.username.slice(0, 2)}
            </div>
            <div className="min-w-0 leading-tight">
              <div className="text-xs font-semibold text-slate-800 dark:text-slate-100 truncate">{user.full_name}</div>
              <div className="font-mono text-[10px] text-slate-400 uppercase">{user.role}</div>
            </div>
          </div>
          <button
            onClick={() => {
              onCloseMobile?.()
              logout()
              router.push('/login')
            }}
            title="Sign out"
            aria-label="Sign out"
            className="p-1.5 rounded-md text-slate-400 hover:text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40 transition-colors shrink-0"
          >
            <LogOut className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    </>
  )

  return (
    <div className="min-h-screen flex bg-[#F8FAFC] dark:bg-[#0B0F17] text-slate-900 dark:text-slate-100">
      {/* Desktop Left Sidebar */}
      <aside
        aria-label="Workspace navigation"
        className="hidden lg:flex w-56 bg-white dark:bg-[#111827] border-r border-slate-200 dark:border-slate-800 flex-col justify-between shrink-0 sticky top-0 h-screen"
      >
        {renderSidebarBody()}
      </aside>

      {/* Mobile Slide-Over Sidebar Drawer */}
      {mobileNavOpen && (
        <div
          className="fixed inset-0 z-50 lg:hidden flex bg-slate-950/60 backdrop-blur-sm"
          role="dialog"
          aria-modal="true"
          aria-label="Mobile navigation drawer"
          onClick={() => setMobileNavOpen(false)}
        >
          <aside
            onClick={(e) => e.stopPropagation()}
            className="w-64 max-w-[85vw] bg-white dark:bg-[#111827] border-r border-slate-200 dark:border-slate-800 flex flex-col justify-between h-full overflow-y-auto shadow-2xl"
          >
            {renderSidebarBody(() => setMobileNavOpen(false))}
          </aside>
        </div>
      )}

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Quiet Responsive Top Chrome */}
        <header className="h-14 bg-white/80 dark:bg-[#111827]/80 backdrop-blur-md border-b border-slate-200 dark:border-slate-800 px-3 sm:px-6 flex items-center justify-between gap-2 sticky top-0 z-30">
          <div className="flex items-center gap-2 sm:gap-3 min-w-0">
            <button
              type="button"
              onClick={() => setMobileNavOpen(true)}
              aria-label="Open navigation menu"
              className="p-2 -ml-1 rounded-lg text-slate-600 dark:text-slate-300 hover:bg-slate-100 dark:hover:bg-slate-800 lg:hidden shrink-0"
            >
              <Menu className="w-5 h-5" />
            </button>
            <span className="text-sm font-semibold text-slate-900 dark:text-white font-heading truncate">
              {NAV_ITEMS.find((n) => pathname === n.href || pathname.startsWith(n.href + '/'))?.name || 'Workspace'}
            </span>
            <span className="hidden sm:inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-slate-100 dark:bg-slate-800 text-[11px] font-medium text-slate-600 dark:text-slate-300 shrink-0">
              Human-in-the-loop Enforced
            </span>
          </div>

          <div className="flex items-center gap-1.5 sm:gap-2.5 shrink-0">
            <button
              type="button"
              onClick={() => setCmdOpen(true)}
              aria-label="Open quick command search"
              className="md:hidden p-2 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            >
              <Search className="w-4 h-4" />
            </button>
            <button
              type="button"
              onClick={() => setCmdOpen(true)}
              className="hidden md:inline-flex items-center gap-2 px-3 py-1.5 rounded-lg border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/60 text-xs text-slate-500 dark:text-slate-400 hover:border-indigo-300"
            >
              <Command className="w-3.5 h-3.5" />
              <span>Search or run agent...</span>
              <kbd className="font-mono text-[10px] px-1 rounded bg-white dark:bg-slate-900 border border-slate-200 dark:border-slate-700">
                Ctrl+K
              </kbd>
            </button>

            <button
              type="button"
              onClick={toggleTheme}
              aria-label="Toggle dark mode"
              className="p-2 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            >
              {dark ? <Sun className="w-4 h-4 text-amber-400" /> : <Moon className="w-4 h-4" />}
            </button>

            <Link
              href="/approvals"
              aria-label={`Pending approvals: ${pendingCount}`}
              className="relative p-2 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 transition-colors"
            >
              <Bell className="w-4 h-4" />
              {pendingCount > 0 && (
                <span className="absolute -top-1 -right-1 bg-rose-600 text-white font-mono text-[10px] font-bold px-1.5 rounded-full">
                  {pendingCount}
                </span>
              )}
            </Link>
          </div>
        </header>

        <main id="main-content" className="flex-1 p-3 sm:p-5 lg:p-6 max-w-[1440px] w-full mx-auto min-w-0">
          {children}
        </main>
      </div>

      <CommandPalette open={cmdOpen} onClose={() => setCmdOpen(false)} />
    </div>
  )
}
