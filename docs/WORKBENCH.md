# Clear Leaf Workbench

The Workbench is the working local Streamlit application. The [design history](CLEARLEAF_DESIGNS.md) describes the earlier alternatives.

> **23 November 2026 update.** The review screen now opens with a summary card and a
> required-details progress bar, groups the queue (To do, Waiting on the referrer, Could
> not be read, Reviewed), and shows each value's source line under its field. Some button
> and panel names below predate this update. See [the list of improvements](IMPROVEMENTS_20261123.md).

> **2 December 2026 update.** Documents are read by rules first; the AI is shown only the lines the rules could not read and fills blank details only. Under **Local setup and diagnostics → How documents are read**, "AI and rules (recommended)" is the default and "Rules only, no AI" works without the model or a graphics card. See [rules first, AI second](RULES_FIRST_20261202.md) for what changed and the list of settings.

## Start and review

Run **Launch Clear Leaf.cmd** and open [the local app](http://127.0.0.1:8501). The launcher selects **revised QLoRA Qwen3 8B (`referral-refinement-v2:q4`), thinking off**, default-on intake-v2 guidance and automatic OCR. The app supports 70 intake fields with a 4,096-token output allowance and bounded splitting. See [the latest scope audit](SCOPE_AUDIT_20261120.md) and [change history](CHANGELOG.md).

1. Choose New and attach referral/supporting documents together. Processing starts automatically. The expandable intake area also accepts pasted text and an example.
2. Search the queue to reopen a case; Reviewed filters saved reviews. The queue shows the 50 newest matches.
3. Read Missing information and issues directly under the referral header. Required issues and source-quality warnings stay visible. Additional information to check opens separately, with a count. Review field focuses the appropriate control without changing the field order.
4. Review Patient, Referral, Clinical and Reports in the normal page flow. Patient has Demographics, Coverage and Authorization sections. Source opens the collapsed viewer at the bottom and selects its evidence; Return to [field] restores focus to the exact input. Page/document selection, full-page text and Original document remain available.
5. Edit fields and explain corrections, applicability decisions, or identity confirmations in Review decisions and note. Save changes persists the draft. Confirm source review before Save reviewed.
6. **Copy referral details** copies all populated saved fields across every group, with available sources and review warnings. **Copy intake summary** opens the deterministic saved summary and its native copy control. Export information request downloads the required-information request. Nothing is sent.

For ambiguous numeric dates, open **Documents and recovery**, select auto, DMY or MDY for the document, and apply the date order. Current extraction is reassessed without another model call; staff decisions need reconfirmation. Historical extraction must first be explicitly reprocessed. Supporting-report-only cases show available matched facts and a prominent referral-request requirement; they cannot become referral-ready without the request.

Reviewed remains separate from complete; outstanding items can remain. Unsaved edits survive group/source/case navigation. A separate recovery copy is written to the local database when an input change reaches the app (leave the field or press Enter); text still being typed has not yet been copied. The status below the review note reports the recovery time or a storage failure. Recovery copies do not change saved results or mark a referral reviewed. Copy/export and packet changes remain blocked while current edits are unsaved.

After refresh or restart, reopen a referral marked **Recoverable edits**, open **Draft recovery**, and choose **Recover draft**. Each window keeps an independent copy. Recovering resets the source-review checkbox; saving or discarding removes that window's recovery copy. Recovery copies are included in the normal database backup.

If another window saves or the packet is reprocessed, pending edits remain visible and saving is blocked. Compare **Your edit** with **Latest saved**, then choose **Apply my edits to the latest referral** or discard them. Applying preserves only changed fields and applicability choices, plus the note, retaining newer saved values in untouched fields. Check source, identity and dated staff confirmations again. Storage also rejects a revision change that happens during a save. If the latest packet has no current result, retry processing before applying edits. Persisted cases use local application storage, separate from the prototypes' browser localStorage.

## Delete and restore referrals

Choose **Delete referral** in the header, then **Move to Trash** to confirm. Cancel, Escape or closing the dialog leaves the referral active. Deletion is unavailable while edits are unsaved or processing is running.

The referral disappears from active queues and subsequent duplicate checks. **Undo** restores the last deletion. **Trash** in the action rail opens a searchable list with deletion dates and individual Restore buttons. Restoring retains original files, corrections, saved review state and history. There is no automatic purge, permanent delete or bulk delete.

Storage version 3 added a nullable `deleted_at` timestamp; version 4 adds a separate `working_drafts` table without changing saved reviews. The separate clinical result schema is 4 for expanded checks; earlier reviews remain readable with new checks Not assessed until Recheck expanded checklist is selected. Trashed cases reject new processing/saving; late jobs cannot restore them. Historical review results remain point-in-time records.

## Office requirements

Open Setup to edit conditional coverage/authorization settings, individually required fields, specialty records and optional clinical freshness limits. Nothing is written until Save checklist. No specialty requirements are assumed. Saving settings preserves existing reviews and requires a recheck before current saves/exports. Dated staff confirmations are under Review decisions and note. See [the detailed guide and focused validation](COMPLETENESS_V3.md).

The [Standard outpatient screening preset](SCREENING_DEFAULTS.md) is already selected in Setup. Always-on screening and automatic conditional checks appear above the optional office requirements. Existing office choices are retained; staff confirmation answers stay blank. Clinical schema 4 also compares documented requested codes, visits and service dates with authorization scope. Prior reviews remain historical until rechecked.

## Documents and recovery

Expand Documents and recovery below the review decisions to download originals, explain exclusion/restoration, or retry processing. Save/discard edits before changing the packet. Packet changes invalidate earlier review and retained corrections require reconfirmation.

The OCR rotation update compares right-angle reading confidence when orientation detection is uncertain. Retry processing refreshes pages made by older OCR code while preserving originals. Explicit field labels are cross-checked before value validation; unsupported narrative values remain rejected. Source-context annotations are excluded from clinical values, and wrapped dated entries and email spacing remain source-backed.

Existing limits remain: printed English, 20MB per file, 50 physical/virtual pages per case, and no supported handwriting recognition. Image-only content inside DOCX requires export to PDF. OCR/source text may contain errors; inspect originals. Use synthetic or properly de-identified pilot documents. See [pilot setup and limits](PILOT.md) and [storage/recovery guidance](../README.md#data-and-recovery).

## Scope

The issues-first update uses normal page scrolling, keeps source documents collapsed until opened, and retains the fixed save/export bar. Selecting another referral returns to its header and issues, with source documents collapsed; unsaved corrections remain in the session and their recovery copies remain on this PC.

The earlier issues-first update passed 134 tests, including migration, Trash/restore persistence, stale-write rejection, draft preservation and deferred original-file loading. Playwright checked isolated synthetic cases at 1280×900, 1440×1000 and 1920×1080, including required/informational ordering, source navigation, deletion confirmation, restore and keyboard focus. Actual Chrome page zoom at 200% was also checked at 1440×1000 (720×500 CSS layout), using a separate private browser profile and an existing synthetic referral without editing its saved data. With the native queue collapsed, fields stack, keyboard source navigation works, and focused controls remain above the footer without horizontal overflow. Screenshots are in `output/playwright/`; `issues-first-actual-200-*` records actual zoom and `issues-first-200-percent.png` records the earlier equivalent reflow. Screen-reader testing remains outside this verification. For the subsequent expanded completeness changes, 157 tests passed and the authorized twelve-packet model check is documented separately; no training, model-comparison, OCR-comparison or hardware benchmarks were restarted.

The [root design system](../DESIGN.md) describes the selected implementation. Earlier design sidecars and logo-prompt records are retained in the development workspace. The app includes its approved local leaf logo. Those historical design records do not establish verification of the current release; native 200% zoom remains unverified for the latest repairs.

This remains a local administrative pilot with no outbound sending or clinical triage. Legacy root product-schema drift remains outside UI scope. No mobile support, deployment certification, clinical accuracy, or measured time-savings claim is implied.

