# Improvements, 23 November 2026

This is the list of what changed in Clear Leaf on 23 November 2026, written in plain
words. The model weights, the pinned model download and the installer were not changed.
All test documents are fictional. For the order of work, the settings and how the app
now leans less on the AI and the graphics card, see
[rules first, AI second](RULES_FIRST_20261202.md).

## 1. Reading the document (rules)

- **Recognises a referral from what it says, not only from its title.** A letter, fax
  cover, e-referral or email note with no "Referral" heading is now recognised when it
  has at least two signs of a referral (for example a request sentence such as "Could
  you please see…" and a doctor's sign-off). Reply letters are never treated as
  referrals. The screen says when a referral was recognised from its contents.
- **Finds the reason for referral inside a sentence.** "Could you please see Jane
  Citizen for review of her asthma" now fills the reason for referral.
- **Reads the sign-off block.** The doctor's name, practice, phone, fax and email at the
  foot of a letter are read as the referrer's details.
- **Shared label file.** `referral_bot/labels.json` lists the different ways forms write
  the same label ("DOB", "Date of birth", "D.O.B."). The rules, the scan reader and the
  model check all use this one list, so adding a variation is a one-line change.
- **More date formats.** Dates written as `17.11.2026` or `17-11-2026` are read. A date
  that could be read two ways (`05.02.1971`) is still asked about, never guessed.
- **Fax forms.** "To: Clinic name (Endocrinology)" fills the requested specialty.
- **Family and carer numbers.** "Best contact is Maria (mother) on …" is stored as the
  patient's contact, never as the referrer's phone.
- **Fewer wrong readings.** Fixed: imaging findings lost when the letterhead sits below
  the title; prose mistaken for a label; a number accepted as a patient name; address
  lines running into the next field; certificates treated as referrals.

Added 2 December 2026:

- **Packed lines are split.** "Pt: ACHEBE, Desmond   DOB 21.07.1963   Ph 0491 570 110" gives
  the name, date of birth and phone. "From: Dr Helena Voss, Stonebridge General Practice"
  gives the doctor and the practice.
- **Memo-style referrals.** "From", "To", "Subject" and "Hospital" on their own line are
  read as labels, so an internal consultation request fills the referral details.
- **A value stops at the next label**, even a label the app does not know, and a heading
  under a signature is never taken as the practice name.
- **Details in brackets after the patient's name** are read: "(MRN 959704, DOB 23/10/1962)".
- **Hospital records fill the report boxes:** examination, bloods, imaging and the working
  diagnosis with its code.
- **Rules only, same 25 referrals:** 198 right, 0 wrong, 44 blank (162 / 0 / 80 before).

## 2. Reading scans (OCR)

- **Fewer false alarms from the scan double-check (2 December 2026).** A date of birth or
  record number is no longer withheld because the second reading added a full stop,
  dropped "(Age 67)" or put a space inside a number. A different digit is still withheld.

- **Labels stay with their values.** A layout step puts scanned text back into reading
  order, row by row, and pairs each label with the value beside or beneath it, including
  on tilted pages and wrapped lines.
- **Typed pages with a small logo keep their typed text.** A page is only sent to OCR
  when the image covers a meaningful share of the page, or the text layer is damaged.

## 3. The AI model step

- **Rules win on lines they already read.** The model is asked about the lines the rules
  could not read. When both read the same labelled line, the labelled reading is used.
- **The AI fills blanks only (added 2 December 2026).** A detail the rules already read
  in a document is settled; the AI's reading of that same detail from elsewhere is not
  used. Patient name, date of birth and patient number are the exception: a different
  reading of those is still shown, because that is how a wrong-patient page is caught.
  A list the rules partly read (for example medications) is not added to by the AI.
  `REFERRAL_AI_BLANKS_ONLY=0` restores the earlier behaviour. Not yet tried with the
  real model.
- **Stricter checks on what the model says.** A model value is kept only when its words
  and numbers appear in the cited line, a phone number is complete, it does not
  contradict a label, and it is not a negated statement ("no known allergies").
- **One bad answer no longer fails the document.** A value the model cites to a blank
  line is left out, and the rest of the document is kept.
- **Less wasted work.** Sections the rules have fully covered are not sent to the model.
- **Graphics card.** Before processing, the app asks the local model service to unload
  other models, and warns when its own model is not fully on the graphics card (which
  makes it several times slower).
- **Switches, all off by default at the time (the short prompt became the default on 3 December 2026):** `REFERRAL_WHOLE_PAGE=1` (send whole pages),
  `REFERRAL_PROMPT=short` (shorter instructions), `REFERRAL_THINKING=0/1`.

## 4. The review screen

- **Summary card.** One headline says what to do next ("Ready to process — nothing
  missing from this referral" or what is missing), with a bar showing "N of M required
  details found".
- **Where each value came from.** Under each field: "In the document, page 1, line 3:
  "From: Dr Helena Voss…"". Each field also shows a small status; only fields that need
  checking stand out.
- **Queue in groups.** To do, Waiting on the referrer, Could not be read, Reviewed.
  Untitled cases show their file name; times are short ("9:27 PM", "23 Nov").
- **One main button.** Only the next sensible action is filled in.
- **Plain words.** "Reason for referral" instead of "requested service"; "Rules only, no
  AI" instead of technical names; failures are explained in plain words with a "Try
  again" button, and the technical text is kept under "Technical details (for support)".
- **Empty fields stay visible** so staff can fill them by hand. Only the Coverage and
  Authorization groups fold away when empty.
- **Readability.** One font throughout, 12 px minimum text, stronger contrast, readable
  locked fields.
- **Baseline checklist.** The default required list now includes relevant history,
  current medications and allergies. Offices can remove those three in Setup.

## 5. Record of each run

After each document is processed the app writes a short plain-text summary and a
detailed file to `run-results/app-runs/<date_time_case>/`: what was read, by which
step, what was withheld and why, how long it took, labels the app did not recognise,
and how much of the model was on the graphics card. This folder is local and is
excluded from Git.

## Measured

- **Automated checks:** see the changelog entry for this date for the count run from
  this source folder.
- **25 new fictional text referrals, rules only (no AI, no graphics card):**

  | | Right | Wrong | Blank |
  |---|---|---|---|
  | Before | 76 | 15 | 151 |
  | After (23 November) | 162 | 0 | 80 |
  | 2 December | 198 | 0 | 44 |

  All 25 are now recognised as referrals; the reason for referral is found in 21 of 25.
  The remaining blanks are mostly fax forms with several details packed on one line,
  unlabelled addresses and phone numbers in letters, and dates that can be read two ways.
  These rules were developed against these same 25 files, so this is a progress check,
  not an independent accuracy figure.

## Not measured or not done

- No new scored run of the AI model on these 25 referrals.
- No before/after test of the short prompt or of whole-page reading.
- Each click still takes roughly half a second or more to redraw.
- A full side-by-side source pane was not built; the source line under each field
  stands in for it.
- No clean-PC install, clinical validation or staff-time measurement.
