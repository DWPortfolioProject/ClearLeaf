# Using the Clear Leaf workbench

Launch **Launch Clear Leaf.cmd** after installation. Use fictional printed-English documents for testing. Normal extraction uses the revised QLoRA Qwen3 8B model with thinking off; the deterministic baseline is an explicit comparison option under Local setup and diagnostics.

1. Choose New and attach the referral and its supporting documents together. Processing starts automatically. You can also paste text or open the supplied example.
2. Read required issues and source-quality warnings. Open Additional information to check for optional checks.
3. Review Patient, Referral, Clinical and Reports. Patient has Demographics, Coverage and Authorization sections. Review field focuses its existing position without changing field order.
4. Choose Source to inspect the cited document/page/lines. Original document and full-page text are available. Return to [field] restores focus to the input.
5. Correct values and enter a review note explaining corrections, applicability decisions or identity confirmations. Save changes persists the result. Save reviewed additionally requires source confirmation; reviewed does not mean complete.
6. Copy intake summary and Export information request use saved information. Exports and packet changes are blocked while current edits are unsaved. Nothing is sent externally.

## Draft recovery and competing windows

Leaving a field or pressing Enter sends its changed value to the app and creates an independent recovery copy in the local database. Unsubmitted text is not yet copied. Recovery status and failures appear below the review note.

After refresh/restart, reopen a referral marked Recoverable edits and choose Draft recovery. Recovery does not itself update saved results or mark the case reviewed. Saving or discarding removes that window's recovery copy.

If another window saves or the packet changes, your pending edits remain visible and stale saving is blocked. Compare Your edit with Latest saved, then explicitly apply your edits or discard them. Applying keeps newer saved values in untouched fields and requires source, identity and dated staff confirmations again.

## Documents, settings and deletion

Use Add documents for follow-ups. Packet changes invalidate previous signoff. Documents and recovery offers download, reasoned exclusion/restoration, and processing retry. Originals and history are retained.

OCR compares right-angle reading confidence when orientation detection is uncertain. Source evidence still maps to the original image. Retry processing refreshes pages produced by older OCR code. Explicit field labels correct model copying errors before value validation; unsupported narrative values still fail. Source-context annotations stay separate from clinical values.

Delete referral moves a saved case to recoverable Trash after confirmation. Undo and Restore preserve its documents and review history; there is no permanent-delete action. Save/discard edits before deleting or changing the packet.

Setup contains the office checklist. Save checklist writes requirements; staff confirmations remain separate from extracted facts. Changed requirements require rechecking affected results. The default preset performs administrative screening and does not establish payer eligibility, authorization validity with an insurer, clinical appropriateness or document authenticity.

All data is local under `data`. Close the app before backing it up; see [INSTALL.md](../INSTALL.md). The application is experimental, requires staff source review, and has no outbound sending or clinical triage.
