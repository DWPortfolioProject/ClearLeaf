# Rules first, AI second: how Clear Leaf reads a referral

*2 December 2026. Written in plain words. All test documents are fictional.*

Clear Leaf used to lean on its AI model for most of the reading. It now reads a
referral with **written rules first** and uses the AI only for what the rules could not
read. The rules run on the ordinary processor in a fraction of a second and need no
graphics card (GPU). This page explains the order of work, what improved, the settings,
and what has and has not been measured.

## The order of work

1. **Read the page.** Typed text is taken as it is. Scans are read twice by two
   different scan readers.
2. **Rules read everything they can.** Labels ("DOB:", "Referring doctor:"), letter
   sign-offs, request sentences ("Could you please see…"), fax lines that pack several
   details together, memo headers ("From / To / Subject") and hospital-record sections.
3. **The AI is shown only the lines the rules could not read.** A section the rules
   read completely is not sent to the AI at all.
4. **The AI fills blanks only.** A detail the rules already found is settled. The AI
   cannot add to it or contradict it.
5. **Every AI answer is checked against the page.** Its words and numbers must appear
   in the line it points to, or the answer is left out.
6. **Staff review.** Each value shows the page and line it came from.

One exception to step 4, kept on purpose: the AI may still report a *different* patient
name, date of birth or patient number. That is how a page belonging to the wrong
patient is caught.

## What is better

- **More is read with no AI and no graphics card.** On the same 25 fictional text
  referrals (242 scored details), rules alone:

  | When | Right | Wrong | Blank |
  |---|---|---|---|
  | Before 23 November | 76 | 15 | 151 |
  | 23 November | 162 | 0 | 80 |
  | 2 December | 198 | 0 | 44 |

  All 25 are recognised as referrals. The rules were written while looking at these
  same files, so this is a progress check, not an independent accuracy figure.
- **Wrong answers from the rules on those files went from 15 to 0.** A value that might
  be wrong (a date readable two ways, two scan readings that disagree) is asked about,
  never guessed.
- **Less text goes to the AI.** On those 25 referrals the lines left for the AI fell
  from 333 to 113 of 689 on 23 November. On 2 December, counting every non-blank
  line, they fell again from 162 to 146 of 749. The two counts used different
  counting methods, so compare within each pair, not across them.
- **Scans: fewer false alarms.** A date of birth or record number is no longer held
  back because the second reading added a full stop or a space. A different digit is
  still held back. On 53 fictional hospital documents, 43 of the 47 with patient
  details now give both date of birth and record number (37 before).
- **One bad AI answer no longer fails a document.** That answer is dropped and the
  rest is kept.
- **Predictable.** The same page gives the same rule reading every time, and each
  value can be traced to its line.

## Lighter on the graphics card

- **"Rules only, no AI"** (left panel, *Local setup and diagnostics* → *How documents
  are read*) processes a referral with no AI model and no graphics card. It now fills
  most labelled details by itself; anything written only in sentences is left for
  staff.
- **With the AI on, it has less to do.** It sees fewer lines, skips fully read
  sections, and its answers are only used for blank details.
- **The card is cleared first.** Before processing, the app asks the local model
  service to unload other models, and warns when its own model is not fully on the
  graphics card (which makes it several times slower).
- **The model was unchanged by this step.** On 3 December 2026 it was replaced by a
  fine-tuned Qwen3 1.7B (1.8 GB); see [the model change](MODEL_CHANGE_8B_TO_1.7B.md).

## What has not been measured

- **No timing or graphics-card usage test was run.** "Less work for the AI" is counted
  in lines and details, not in seconds or memory.
- **No scored run with the AI on** since these changes, so the combined result of
  rules plus AI on the 25 referrals is not known.
- "AI fills blanks only" does not shorten the AI step by itself: the AI is shown the
  same lines; fewer of its answers are used.
- A list the rules partly read (for example medications) is not added to by the AI.
- Whole-page reading and the short prompt are untested and off.
- No clean-PC install, clinical validation or staff-time measurement.

## Settings

Set these as environment variables before starting the app. Most offices need none of
them; the launcher sets the model, its address and the scan reader.

| Setting | Default | What it does |
|---|---|---|
| `REFERRAL_AI_BLANKS_ONLY` | `1` (on) | AI fills only details the rules left blank. `0` lets the AI add to details the rules already read. |
| `REFERRAL_FREE_GPU` | `1` (on) | Ask the local model service to unload other models before processing. `0` leaves them loaded. |
| `REFERRAL_WHOLE_PAGE` | `0` (off) | `1` sends each whole page to the AI instead of only the unread lines. Untested. |
| `REFERRAL_PROMPT` | `short` | One short set of AI instructions, which the model was trained with. `long` uses the earlier three-layer instructions. |
| `REFERRAL_THINKING` | off | `1` or `0` forces the model's thinking step on or off. |
| `REFERRAL_LABEL_FILE` | `referral_bot/labels.json` | Another file of label variations ("DOB", "D.O.B.", "Date of birth"). |
| `REFERRAL_RESULTS_DIR` | `run-results/` | Where the record of each run is written. |
| `REFERRAL_DATA_DIR` | `data/` | Where cases and original files are stored. |
| `REFERRAL_POLICY_PATH` | `clinic_policy.json` | The office checklist file. |
| `REFERRAL_OCR_ENGINE` | `auto` | Which scan reader to use. |
| `REFERRAL_MODEL` | `clearleaf-qwen3-1.7b:q8` | The local model name. |
| `REFERRAL_OLLAMA_URL` | set by the launcher | Address of the local model service on this PC. |

A new label variation is a one-line addition to `referral_bot/labels.json`; the rules,
the scan reader and the AI check all use that one list.

## Where to look

- Each processed case writes `summary.txt` to `run-results/app-runs/`: how many lines
  the rules read, how many were left for the AI, what was held back and why, and how
  much of the model was on the graphics card.
- [Improvements, 23 November 2026](IMPROVEMENTS_20261123.md) lists every change.
- [Changelog](CHANGELOG.md) has the technical record.
