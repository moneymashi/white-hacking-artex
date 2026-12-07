# Design

## Source of truth
- Status: Active
- Last refreshed: 2026-11-03
- Primary product surfaces: authenticated dashboard and site monitoring panel.
- Evidence reviewed: web/src/app/(main)/dashboard/page.tsx, web/src/components/ui/card.tsx, ../config/kblife-assessment.json, ../scripts/kblife_on_demand_assessment.py.

## Brand
- Preserve ARTEX theme, typography, cards and spacing. Trust comes from timestamps and observed evidence. Avoid synthetic findings.

## Product goals
- Show current state of the eight authorized public sites and collection freshness. Success: each site has a clear result, timestamp and available HTTP/TLS/header metrics.
- Autonomous exploitation and fabricated task totals are outside this panel.

## Personas and jobs
- Security operator checks reachability, policy signals and unresolved observation failures.

## Information architecture
- Keep existing navigation. Put site monitoring before generic activity on /dashboard: summary cards, freshness notice, per-site table.

## Design principles
- Unknown is distinct from healthy. Failed collection never means no vulnerabilities. Observation metrics remain separate from confirmed findings.

## Visual language
- Reuse semantic theme colors, existing fonts and card radius. Responsive grids and a horizontally scrollable table. No new animation or imagery.

## Components
- Reuse Card, Badge and standard buttons. Add a site monitoring component with loading, missing-data, stale, error and populated states.

## Accessibility
- Semantic headings and table headers, keyboard refresh button, visible text for every status. Do not encode state with color alone.

## Responsive behavior
- Cards wrap on mobile; table scrolls without hiding data. No hover-only controls.

## Interaction states
- Loading and fetch errors visible; last successful data may remain but error must be visible. Empty shows no measurements. Older than 26 hours is stale. Refresh reloads stored observations only.

## Content voice
- Korean operator-facing labels. State sampled status and timestamp. Header absence is a review signal, never a confirmed vulnerability.

## Implementation constraints
- Existing Next.js/React/Tailwind and authenticated Go API. No new dependency. API reads a fixed local snapshot; dashboard reads never trigger external scanning. Test data normalization, failure counts and auth boundary; build and typecheck UI.

## Open questions
- Other-device browser screenshot validation depends on browser tooling availability. New check cadence follows the existing 07:00 KST schedule.
