# UI Design — BETM Document Intelligence Assistant

This is the "Design" doc for the RAG project category — covers layout,
visual tone, and key screen states for the demo chat interface.

## 1. Design Principles
- **Trustworthy over flashy.** BETM is a trading firm; the #1 requirement
  is verifiable, citation-backed answers — the UI should make citations
  impossible to miss, not tuck them away in a footnote.
- **Analyst tool, not consumer chatbot.** Dense, information-forward,
  minimal decoration. Think Bloomberg Terminal / internal research tool,
  not a marketing chatbot widget.
- **Source is always one click away.** Every citation should visibly link
  back to the originating document.

## 2. Layout (desktop, primary view)

```
┌─────────────────────────────────────────────────────────────────────┐
│  BETM Document Intelligence          [Solicitation: DSP VI ▾]  ⚙    │  <- header
├───────────────────┬─────────────────────────────────────────────────┤
│                    │                                                 │
│  DOCUMENT LIBRARY  │   Ask a question about auction documentation    │
│  ────────────────  │   ┌───────────────────────────────────────┐    │
│  ▸ RFP Rules        │                                            │    │
│  ▸ Appendix 0-12     │   [chat message thread renders here]      │    │
│  ▸ Bidder Webcast     │                                            │    │
│  ▸ P1 / P2 Inserts    │                                            │    │
│                    │                                                 │
│  [+ 6 more]        │   ┌───────────────────────────────────────┐   │
│                    │   │ Type a question...              [Send] │   │
│                    │   └───────────────────────────────────────┘   │
└───────────────────┴─────────────────────────────────────────────────┘
```

- **Left panel (Document Library):** collapsible list of ingested
  documents, grouped by category (RFP Documents, Webcasts, Inserts). Lets
  the analyst confirm what's actually in scope — builds trust before they
  even ask a question.
- **Center panel (Chat):** the primary work area. Message thread + input.
- **Header:** solicitation/round selector (relevant once more than one
  round is ingested), settings icon (not functional in demo, just present
  for credibility).

## 3. Chat Message Anatomy (the most important component)

```
┌─────────────────────────────────────────────────────────────────┐
│ You                                                               │
│ What changed between the March and September auction rules?      │
├─────────────────────────────────────────────────────────────────┤
│ Assistant                                                         │
│ The September release modified the credit threshold in Appendix  │
│ 1 from $X to $Y, and added a new confidentiality clause...       │
│                                                                     │
│  ┌───────────────────────────────────────────────────────────┐  │
│  │ 📄 Sources                                                  │  │
│  │  [1] RFP Rules Appendix 1 - Uniform SMA, p.4 (Mar 2026)      │  │
│  │  [2] RFP Rules Appendix 0 - Addendum, p.2 (Sep 2026)         │  │
│  └───────────────────────────────────────────────────────────┘  │
└─────────────────────────────────────────────────────────────────┘
```

- Citations render as a **distinct, visually separated block** below the
  answer — never inline-only, never collapsed by default.
- Each citation is clickable → opens the source document (or a text
  snippet preview) in a side panel.
- Every answer carries a small confidence/grounding indicator (e.g. a
  green "Grounded in source documents" tag) vs. a clearly different
  treatment when the assistant can't find an answer (see section 5).

## 4. Comparison View (secondary screen)

```
┌─────────────────────────────────────────────────────────────────┐
│  Compare:  [March 2026 ▾]   vs   [September 2026 ▾]     [Compare]│
├─────────────────────────────────────────────────────────────────┤
│  + Additions        │  - Removals         │  ~ Modifications      │
│  ─────────────      │  ──────────────     │  ──────────────       │
│  • New clause...    │  • Removed term...  │  • Threshold changed  │
│    [Source]          │    [Source]          │    [Source]           │
└─────────────────────────────────────────────────────────────────┘
```

Three-column diff layout (Additions / Removals / Modifications) — maps
directly to the comparison prompt structure in `4_PROMPT_SPEC.md`.

## 5. Key States

| State | Treatment |
|---|---|
| Normal answer | Standard message + citation block (section 3) |
| "Not enough information" | Distinct muted/amber styling, clear text: "I couldn't find this in the ingested documents." Never silently guesses. |
| Loading / retrieving | Simple "Searching documents..." indicator — avoid a generic spinner with no label, analysts should see it's doing real retrieval work |
| Empty state (no question asked yet) | Show 3-4 example questions as clickable prompts (e.g. "What's the deadline for Part 1 Proposals?") — helps a first-time demo viewer immediately see the value |

## 6. Visual Style

| Element | Guidance |
|---|---|
| Color palette | Navy/charcoal base, single accent color (e.g. a muted blue or teal) for interactive elements and the "grounded" indicator. Avoid bright/playful colors — this is a finance-adjacent tool. |
| Typography | Clean sans-serif (e.g. Inter, IBM Plex Sans) for UI chrome; a slightly more readable serif or monospace option for quoted source text, to visually distinguish "assistant's words" from "quoted document text" |
| Density | Favor information density over whitespace — this audience wants to scan quickly, not be charmed |
| Icons | Minimal, functional only (document, source-link, search) — no decorative illustration |

## 7. Accessibility / Practical Notes
- Sufficient color contrast for the "grounded" vs "not found" indicators —
  don't rely on color alone, pair with text labels
- Citations must be keyboard-navigable, not just clickable
- Keep the demo UI framework-light (a simple React or plain HTML/CSS chat
  interface is enough — polish time is better spent on retrieval quality
  than visual design for this POC stage)

## 8. What NOT to build for the demo
- No user accounts / login screens (auth is out of scope per `1_PRD.md`)
- No settings panel functionality (icon can be present, non-functional)
- No mobile-responsive layout — desktop only, this is an internal
  analyst tool
