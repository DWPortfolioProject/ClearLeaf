# Using the Clear Leaf workbench

Launch **Launch Clear Leaf.cmd** after installation. Use fictional printed-English documents for testing. Normal extraction uses the revised QLoRA Qwen3 8B model with thinking off; the deterministic baseline is an explicit comparison option under Local setup and diagnostics.

1. Choose New and attach the referral and its supporting documents together. Processing starts automatically. You can also paste text or open the supplied example.
2. Read required issues and source-quality warnings. Open Additional information to check for optional checks.
3. Review Patient, Referral, Clinical and Reports. Patient has Demographics, Coverage and Authorization sections. Review field focuses its existing position without changing field order.
4. Choose Source to inspect the cited document/page/lines. Original document and full-page text are available. Return to [field] restores focus to the input.
5. Correct values and enter a review note explaining corrections, applicability decisions or identity confirmations. Save changes stores the result. Save reviewed also requires you to confirm that you checked the sources; it records staff review even if checklist issues remain.
6. Copy intake summary and Export information request use saved information. Exports and packet changes are blocked while current edits are unsaved. These actions copy text or download a file; they do not send it to a recipient.

## Draft recovery and competing windows

Leaving a field or pressing Enter submits its changed value to the local app and creates a recovery copy for that browser window in the local database. Text still being typed in a field is not yet copied. Recovery status and failures appear below the review note.

After refresh/restart, reopen a referral marked Recoverable edits and choose Draft recovery. Recovery does not itself update saved results or mark the case reviewed. Saving or discarding removes that window's recovery copy.

If another window saves or the packet changes, your pending edits remain visible and stale saving is blocked. Compare Your edit with Latest saved, then explicitly apply your edits or discard them. Applying keeps newer saved values in untouched fields and requires source, identity and dated staff confirmations again.

## Documents, settings and deletion

Use Add documents for follow-ups. Adding or excluding a document requires a new review. Under Documents and recovery, you can download originals, exclude a document with a reason, restore an excluded document, or retry processing. Excluding a document retains its original file and history.

OCR compares reading confidence at right-angle rotations when orientation detection is uncertain. Source evidence still maps to the original image. Retry processing refreshes pages produced by older OCR code. The app cross-checks model values against explicit source labels before validation; some copying errors can be corrected from those labels. Values that fail source validation are rejected. Staff must still check accepted values against the original document.

Delete referral moves a saved case to recoverable Trash after confirmation. Undo and Restore preserve its documents and review history; there is no permanent-delete action. Save/discard edits before deleting or changing the packet.

Setup contains the office checklist. Save checklist writes requirements; staff confirmations remain separate from extracted facts. Changed requirements require rechecking affected results. The default preset performs administrative screening and does not establish payer eligibility, authorization validity with an insurer, clinical appropriateness or document authenticity.

With the supplied launcher, referral documents, results and review history are stored in the local `data` folder. The app sends model requests only to this computer and does not report referral data to the project author. OneDrive or another sync service can still copy files if you put the app in a synced folder. Close the app before backing it up; see [INSTALL.md](../INSTALL.md).

The latest 25-PDF development run recovered 839/876 reference facts, returned nine extra or incorrect values and missed 37 facts. Processing completed for all 25 PDFs; completion does not mean error-free extraction. See [MODEL_CARD.md](../MODEL_CARD.md) for scoring scope and evidence. Every referral requires staff source review. The app does not send referrals or assign clinical urgency.
