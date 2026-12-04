# Using the Clear Leaf workbench

Launch **Launch Clear Leaf.cmd** after installation. Use fictional printed-English documents for testing. The app reads each referral with written rules first, then uses the fine-tuned Qwen3 1.7B model, thinking off, only for lines the rules could not read. **Rules only, no AI** is an explicit option under Local setup and diagnostics.

## Add referrals

1. Choose **New**. Attach the referral and its supporting documents, or paste text.
2. If you attach more than one file, the app asks before reading anything:
   - **One patient**: the files are read together as one referral.
   - **Different patients**: each file becomes its own referral. They are read one after another, with "Reading referral 2 of 5" shown, and listed under **Just added** with Open buttons.
3. Reading starts once you have chosen. A single file starts straight away.

## Review a referral

1. Read required issues and source-quality warnings. Open Additional information to check for optional checks.
2. Review Patient, Referral, Clinical and Reports. Patient has Demographics, Coverage and Authorization sections.
3. Choose **Source** to inspect the cited document, page and lines. The original document and full-page text are available.
4. Correct values and enter a review note explaining corrections, applicability decisions or identity confirmations. **Save changes** stores the result. **Save reviewed** also requires you to confirm that you checked the sources; it records staff review even if checklist issues remain.
5. Copy intake summary and Export information request use saved information. Exports and packet changes are blocked while current edits are unsaved. These actions copy text or download a file; they do not send it to a recipient.

A document that is not recognised as a referral (for example a clinic note sent on its own) has its referral fields withheld and says so. Add the referral letter to the same case and it is read again with the letter included.

## The referral list

The list on the left groups referrals by what they need, such as to do, waiting on the referrer and could not be read. Reviewed referrals have their own page. Statuses are written in plain words, such as "Waiting to be read", "Being read now", "Could not be read", "No referral letter yet" and "Patient not confirmed".

**Select several** opens a page with a tick box for each referral. Filter by group, or by "No patient name found", tick the ones you want or **Tick all shown**, then choose **Move to Trash** or **Read again**. Nothing changes until you press a button and confirm.

## Trash

Deleting a referral moves it to Trash after confirmation. On the **Trash** page, tick the referrals you want, then:

- **Put back** returns them to the list with their documents and review history.
- **Delete for good** removes them and their stored documents permanently. You must tick "I understand these referrals cannot be brought back" first. This cannot be undone.

## Draft recovery and competing windows

Leaving a field or pressing Enter submits its changed value to the local app and creates a recovery copy for that browser window in the local database. Text still being typed in a field is not yet copied. Recovery status and failures appear below the review note.

After refresh/restart, reopen a referral marked Recoverable edits and choose Draft recovery. Recovery does not itself update saved results or mark the case reviewed. Saving or discarding removes that window's recovery copy.

If another window saves or the packet changes, your pending edits remain visible and stale saving is blocked. Compare Your edit with Latest saved, then explicitly apply your edits or discard them. Applying keeps newer saved values in untouched fields and requires source, identity and dated staff confirmations again.

## Documents and settings

Use Add documents for follow-ups. Adding or excluding a document requires a new review. Under Documents and recovery, you can download originals, exclude a document with a reason, restore an excluded document, or retry processing. Excluding a document retains its original file and history.

OCR compares reading confidence at right-angle rotations when orientation detection is uncertain. Source evidence still maps to the original image. Values the model returns must appear word for word on the line it cites; values that fail this check are dropped. Staff must still check accepted values against the original document.

Setup contains the office checklist. Save checklist writes requirements; staff confirmations remain separate from extracted facts. Changed requirements require rechecking affected results. The default preset performs administrative screening and does not establish payer eligibility, authorization validity with an insurer, clinical appropriateness or document authenticity.

With the supplied launcher, referral documents, results and review history are stored in the local `data` folder. The app sends model requests only to this computer and does not report referral data to the project author. OneDrive or another sync service can still copy files if you put the app in a synced folder. Close the app before backing it up; see [INSTALL.md](../INSTALL.md).

On 25 fictional text referrals (242 details) the default app got 221 right, 0 wrong and left 21 blank. See [MODEL_CARD.md](../MODEL_CARD.md) for scope and limits. Every referral requires staff source review. The app does not send referrals or assign clinical urgency.
