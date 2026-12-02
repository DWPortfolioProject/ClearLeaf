# ClearLeaf progress, Setup and copying

## Research and scope

Reviewed 20 November 2026. These are recurring documented problems, not a ranked list of the most common failures. ClearLeaf remains an offline administrative intake workbench; this work adds no sending, scheduling, EHR connection or referral ownership tracking.

| Documented problem | Decision within ClearLeaf's scope |
| --- | --- |
| Incomplete handover information and unclear referral questions | Keep core requirements visible; let the office add requirements without making every optional field mandatory. Preserve existing evidence and missing-information checks. |
| Poor visibility of workflow state | Show processing stage, elapsed time and an approximate remaining-time range. Explicitly distinguish finished processing from a complete or staff-reviewed referral. |
| Configuration that does not match the local workflow | Put office requirements first; collapse specialty reports, freshness, authorization and staff-confirmation settings. Retain all saved rules and stale-save protection. |
| Patient identification errors and incorrect information carried forward | Keep identity/source checks active. Copy saved information with source locations, unresolved required issues and correction provenance. Disable copying while edits need saving or the review needs rechecking. |
| Communication and follow-up failures | Keep the staff-reviewed information request. Broader closed-loop tracking requires a separate product decision. |
Sources informing these decisions:

- [AHRQ Tool 21: Make Referrals Easy](https://www.ahrq.gov/health-literacy/improve/precautions/tool21.html): recommends clear referral information, language access, coverage checks when applicable and coordinated follow-up. These recommendations inform office choices, not universal mandatory fields.
- [IHI/NPSF: Closing the Loop (2017)](https://www.ihi.org/sites/default/files/IHI_NPSF_Closing_the_Loop_Referral_Management_in_EHR.pdf): describes communication, information and workflow breakdowns and supports standardized handovers and visible status.
- [ONC SAFER Guides](https://healthit.gov/clinical-quality-and-safety/safer-guides/) and [implementation guidance](https://healthit.gov/clinical-quality-and-safety/safer-guides/implementing-health-it/): support attention to patient identification, local configuration and testing changes.

## Delivered behavior

The status bar is present on the home and referral views. Starting processing brings it into view. During source extraction it estimates a range from successful local model-call timings and the remaining section count, updating from the current run as observations become available. Before enough information is available it says it is estimating. If an estimate expires it says processing is taking longer. Retries and automatic section splitting remain visible; failure never becomes a 100% success state. Saved job errors remain visible after refresh. The range is approximate, not a calibrated accuracy guarantee; scanned-page reading has no reliable advance estimate.

Setup now shows nine core requirements, additional required fields and date order first. Supporting records/freshness, coverage/authorization/staff checks, and automatic-check explanations are collapsed. Save and Reload remain available in the existing bottom action band. Unsaved settings are labelled. Automatic checks are explanatory text rather than disabled checkboxes. The consultation question is correctly described as optional unless the office requires it. Existing saved choices, defaults and verification rules are preserved.

Copy referral details copies all populated saved fields across Patient, Referral, Clinical and Reports. It includes status, required attention, available source locations, currentness and correction labels. Empty fields are omitted. Clipboard failure shows a manual text-selection fallback. This is separate from the existing full intake-summary export.

No model weights, extraction instructions, context/output limits, clinical review fingerprints, SQLite tables or office-policy defaults changed. The observer forwards the same requests/replies and adds no model calls.

## Verification and rollout

Development used an isolated source/data copy under `work/progress-setup-20261120`. Tests cover retries/splits, terminal states, timing-history corruption, safe HTML, model-call passthrough, all-group copy content, saved-rule round trips, drafts, reload and existing source/save/navigation behavior. Internal-browser checks cover live model stages/estimates, PDF upload, clipboard contents, edit/save gating and desktop/compact Setup. Test evidence and rollout manifests are retained in that work folder.

The mechanical design check produced advisory findings about existing visual tokens and small type sizes; the new controls reuse the incumbent palette and layout. No dependencies or runtime network connections were added.

Browser validation also retained a failed repetitive synthetic long-note run: the unchanged evidence validator rejected an unsupported presenting-complaint value after its repair allowance. The new status correctly exposed that error and recovery path after refresh. This UI update does not claim to resolve every model extraction failure.

Browser test limitation: a repetitive synthetic long note was rejected after its single repair attempt for an unsupported presenting-complaint value. The app retained its source and displayed the saved error rather than accepting the value or reporting success. This UI change does not claim to improve model extraction accuracy. Successful PDF and pasted-text cases, clipboard paste verification, live estimates and saved-edit gating were also exercised.
