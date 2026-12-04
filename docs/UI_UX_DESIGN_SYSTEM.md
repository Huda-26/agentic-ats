# Agentic ATS — Market-Grounded UI/UX Design System

Based on comparative analysis of modern AI-native ATS & talent platforms (**Ashby**, **Juicebox / PeopleGPT**, **Gem**, **Greenhouse AI**, **Linear**, and **Attio**):

## 1. Typography System
- **UI & Headings:** `Plus Jakarta Sans` (display/headings) + `Inter` (high-density tables and body copy), bundled via `next/font/google` so fonts work cleanly offline.
- **Precision Metrics & Provenance:** `JetBrains Mono` with `tabular-nums` for match scores, latency (`ms`), character offsets (`[1072:1080]`), and SHA-256 audit hashes.

## 2. Color Palette (Editorial Light + Deep Carbon Dark Mode)
- **Light Mode:**
  - Canvas: `#F8FAFC` (cool slate off-white) · Surface cards: `#FFFFFF` (`1px` `#E2E8F0` hairline borders, minimal shadow)
  - Primary Brand Accent: Deep Indigo `#4F46E5` (`#4338CA` hover)
  - Agentic Automation / Verified Evidence: Emerald `#059669` (`#10B981`)
  - Human Gate / Warning: Amber `#D97706` · Quarantine / Security: Rose `#E11D48`
- **Dark Mode (Power-User Toggle):**
  - Canvas: `#0B0F17` · Surface: `#111827` · Hairline Border: `#1E293B`
  - Primary Accent: `#6366F1` / `#818CF8` · Verified Emerald: `#34D399`

## 3. Agentic ATS Workflow Patterns
1. **`⌘K / Ctrl+K` Command Surface:** Global keyboard-first launcher to jump across jobs, run the 6-agent pipeline, search candidates, or open approvals/audit.
2. **Visual Agent Pipeline Stepper (SSE + Trace):** Replaces raw JSON debug logs with a 6-stage visual pipeline (`Planner → Extractor → Retriever → Ranker → Critic → Compliance`) showing tool-call pills and latency bars.
3. **Human-in-the-Loop Action Feed:** Dashboard highlights pending HITL approvals alongside live pipeline conversion tiles and active jobs.
4. **Tabbed Agent Copilot Drawer:** Organizes candidate evaluation into `Evidence & Score` | `AI Interview Kit` | `Brief & Outreach` while keeping the `Text Spans` / `Visual PDF` evidence viewer pinned alongside.
