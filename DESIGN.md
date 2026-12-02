---
name: "Clear Leaf Workbench"
description: "Selected desktop workspace for local referral intake and source review."
colors:
  ink: "#22352e"
  muted: "#596b62"
  green: "#245b45"
  line: "#dce3dd"
  sage: "#edf2ed"
  ground: "#f6f8f6"
  rail: "#203e31"
  rail-text: "#d8e7dd"
  rail-active: "#385748"
  queue-hover: "#e1eae0"
  queue-selected: "#dce9da"
  surface: "#fff"
  source-ground: "#eef2ee"
  source-ink: "#2d3930"
  soft-green: "#e7f0e8"
  warning-ground: "#fff6e5"
  warning-ink: "#805214"
  warning-body: "#72552b"
  warning-line: "#e5d4ae"
  focus: "#226bc2"
  evidence: "#f9e6a6"
typography:
  body:
    fontFamily: '"Segoe UI", Arial, sans-serif'
    fontSize: "14px"
    lineHeight: 1.5
  title:
    fontFamily: '"Segoe UI", Arial, sans-serif'
    fontSize: "28px"
    fontWeight: 650
    lineHeight: 1.25
    letterSpacing: "-.025em"
  empty-title:
    fontSize: "34px"
  section:
    fontSize: "18px"
    fontWeight: 650
    lineHeight: 1.35
  caption:
    fontSize: "12px"
    lineHeight: 1.5
  button:
    fontSize: "13px"
    lineHeight: 1.35
  source:
    fontSize: "13px"
    lineHeight: 1.65
rounded:
  button: "7px"
  panel: "10px"
  attachment: "12px"
  evidence: "3px"
spacing:
  tight: "7px"
  control: "9px"
  panel: "15px"
  workspace: "24px"
  pane-gap: "26px"
components:
  button-primary:
    backgroundColor: "{colors.green}"
    textColor: "{colors.surface}"
    rounded: "{rounded.button}"
    typography: "{typography.button}"
  button-source:
    textColor: "{colors.green}"
    padding: "7px 3px"
    rounded: "{rounded.button}"
  queue-selected:
    backgroundColor: "{colors.queue-selected}"
    textColor: "{colors.ink}"
    rounded: "{rounded.button}"
    padding: "13px 10px"
  field-input:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
  attention:
    backgroundColor: "{colors.warning-ground}"
    textColor: "{colors.warning-body}"
    rounded: "{rounded.panel}"
    padding: "15px"
  source-panel:
    backgroundColor: "{colors.source-ground}"
    rounded: "{rounded.panel}"
    padding: "15px"
---

# Design System: Clear Leaf Workbench

## Overview

**Creative North Star: "The intake register"**

Clear Leaf is the selected desktop Workbench, implemented with native Streamlit controls. A forest action rail and searchable sage queue stay beside an issues-first review page. Required attention, additional checks and source-quality warnings precede the editable fields. Source documents are collapsed at the bottom, while a fixed task band keeps saving and saved-data exports within reach.

This updates the preceding chat-led composition following the user's explicit Workbench selection. It preserves confirmed local operation, off-white ground, restrained action color, native controls, written statuses, on-demand evidence, actionable failures, and recovery safeguards. The approved transparent leaf mark supersedes the old blanket restriction on imagery; no external fonts are needed. The three HTML concepts remain historical comparison artifacts rather than root design authority.

**Key Characteristics:**

- Persistent rail and queue with compact operational typography.
- Normal page scrolling for review and source, with only the referral queue scrolling independently.
- Written review state separate from completeness.
- Real local documents, source context, editable drafts, and deliberate saving.

## Colors

Forest and sage organize navigation; green marks primary action, amber marks information requiring attention, and pale yellow marks cited evidence. The frontmatter records actual CSS values; the Streamlit theme declares matching green, ground, sage, and ink.

### Primary

Green is the native primary action color and Source foreground. The deeper rail supports pale labels and a lighter active fill. Soft green provides the Source hover surface.

### Neutral

Ink and muted text sit on off-white ground, sage queue, white fields, and white source paper. Pale dividers rule fields and separate the sidebar. Source ground frames the white paper.

### Named Rules

**The Written State Rule.** Review, processing, field, and missing-information states remain explicit text; color supports their meaning.

**The Evidence Rule.** Pale yellow identifies actual cited source lines. Missing evidence stays explicit rather than becoming an invented highlight.

## Typography

**Display and Body Font:** Segoe UI, Arial, sans-serif. This native face is the confirmed operational choice; the app does not fetch external fonts.

The frontmatter records paragraph body, case identity, section, caption, and source roles. Empty intake uses a larger heading. Source lines become 14px at 1650px and above. Queue names use 14px at weight 650; queue status text uses 12px with line height 1.65. Field-state and bottom-band captions use at least 12px.

Caption containers explicitly use opacity 1 with muted text. Ancestor opacity must not wash out written states. System face usage here is an intentional surface requirement, not a display typography defect.

## Layout

Desktop scope was checked at 1280×900, 1440×1000, and 1920×1080. The native sidebar combines rail and queue in a 1:3.45 column ratio. Total sidebar width is 320px, compacting to 295px at 1350px and below and expanding to 345px at 1650px and above. This differs from the HTML preview's separate 72px rail plus 248px queue.

Main horizontal insets are 24px, compacting to 18px and expanding to 34px at those thresholds. The header contains Add documents and the labeled Delete referral action. Full-width Missing information and issues follows immediately, with required issues first and additional checks explicitly distinguished. The issue list is not a scrolling pane or a collapsed disclosure.

Details follow in normal page flow. Short fields use two columns on wider desktops and stack at compact widths; clinical/report narratives remain full-width. Patient fields have Demographics, Coverage and Authorization subheadings. Required issues and source-quality warnings remain visible; additional checks use a separate neutral disclosure with a count. Review decisions, document recovery, history and processing details precede the final Source documents disclosure. Source opens on demand and retains its document, page and evidence selection across collapse/reopen. Return to [field] restores focus to the exact input, and field order stays stable. Field/source actions use stable anchors and keyboard focus, with instant scrolling and reduced-motion support.

The fixed task band reserves 160px bottom content padding, increasing to 230px below 1050px when actions can wrap. The sidebar retains native collapse controls in compact/zoomed layouts. Empty intake remains capped at 830px. Desktop target sizes are 1280×900, 1440×1000 and 1920×1080; compact reflow supports zoom without claiming a mobile product.

**The Visible Task Rule.** Keep Save changes, Copy intake summary, Export information request and Save reviewed accessible without covering focused controls.

Setup opens a normal-page Office checklist using labeled native inputs and record cards, with an explicit Save checklist action. Core fields remain required; conditional requirements and optional age limits are written in plain language. Invalid record entries show feedback beside the entry. Dated staff confirmations remain separate from extracted facts. Earlier reviews and changed policies show Not assessed until rechecked, and current completion copy says “Configured required checks satisfied—staff review required.”

The Standard outpatient screening preset shows checked read-only controls for always-on and automatic conditional checks, with readable ink labels. Optional office-specific requirements appear separately and default unchecked. These controls configure requirements, never pre-confirm extracted facts or staff decisions.

## Elevation & Depth

Borders, ruled rows, and tonal layering carry depth. Source paper uses `0 4px 14px #0000000c`; the fixed task band uses `0 -4px 12px #00000005`. Native transient controls retain their platform behavior. Avoid decorative depth unrelated to documents or task feedback.

## Shapes

Buttons and queue entries use gently rounded corners, panels a broader curve, and the dashed attachment area the softest corners. Evidence highlights use tight rounding. Inputs, tabs, segmented controls, popovers, and expanders retain native Streamlit shapes and semantics rather than an invented replacement system.

## Components

### Buttons

Save reviewed uses green primary treatment. Save changes and saved-data copy/export remain native secondary actions. General buttons have a 40px minimum height; task-band controls use 43px and compact text. Source uses green text, a 38px minimum height, and soft green hover fill. Focus uses a blue outline (3px, 2px offset); reduced-motion preference removes transitions and smooth scrolling.

### Navigation

New, Queue, Reviewed, Trash and Setup use native Material icons and written labels. Queue entries show identity/status; selected entries use sage fill and readable ink. Search filters the 50 newest matching cases. Setup and diagnostics remain expandable.

### Fields and Decisions

Four native groups retain existing field categories. Inputs and longer textareas sit beside Source controls; ruled rows and small state captions control density. Unsaved edits survive group, source, and case navigation; changed inputs also create independent local recovery copies for each window. Recovery after refresh/restart is explicit and resets source confirmation. Recovery copies remain separate from saved results and reviewed state. A newer saved revision preserves pending edits and requires explicit comparison/application or discard; saves check the expected revision in the database transaction. Save changes persists a draft; Save reviewed requires source confirmation. Corrections and applicability or identity decisions require a note.

### Source, Trash and Recovery

Delete referral uses a confirmation dialog and recoverable Trash. Cancel/Escape is safe. Undo and individual Restore preserve files, saved reviews and history. No purge or permanent deletion is offered. Danger treatment uses muted red text and a labeled trash icon, separated from document attachment.

Source text displays actual document/page/line context with full-page and original-document options. Unsupported evidence remains explicitly missing. Exclusion/restoration, retry processing, review history, and processing details remain available.

### Attention and Task Band

Amber attention separates required issues, additional checks and source quality, with Review field and View source actions. Reviewed never means complete. Unsaved edits disable saved-data copy/export and packet-changing operations until saved or discarded. Copy opens the saved summary in a native popover with its copy control and text download; request export downloads locally and sends nothing.

## Do's and Don'ts

### Do:

- **Do** preserve native keyboard controls, visible focus, written states, and actionable recovery.
- **Do** open the bottom source section at the selected evidence and preserve unsaved edits.
- **Do** distinguish session drafts, persisted changes, reviewed state, and completeness.
- **Do** use the approved local leaf mark and system typography.

### Don't:

- **Don't** turn reviewed status into a claim that all information is complete.
- **Don't** export unsaved edits as persisted results.
- **Don't** invent evidence for an unsupported field.
- **Don't** restore the superseded chat-led composition or alternate themes without a new direction.

Not canonized or repaired: legacy PRODUCT.md schema drift remains outside this UI scope; narrow-screen fallbacks are not a mobile commitment. Interface verification establishes no model accuracy or clinical performance claim.


### Processing, Setup and copying (20 November 2026)

Keep the processing strip above the home/referral content and bring it into view when processing starts. Show a live elapsed clock and approximate remaining-time range; state uncertainty and overruns explicitly. Completion is separate from referral readiness. Keep Setup office requirements first, with advanced rules and automatic-check explanations collapsed. Reuse the fixed action band for Save/Reload. The Referral details copy control copies every populated saved group, retaining provenance and unresolved status; disable it while edits need saving or the review needs rechecking. Preserve the existing leaf palette, native controls and keyboard source navigation.
