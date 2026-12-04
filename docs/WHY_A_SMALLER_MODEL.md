# Why Clear Leaf moved from a Qwen3 8B model to a Qwen3 1.7B model

3 December 2026

Clear Leaf used to read referrals with a fine-tuned Qwen3 8B model. It now uses a
fine-tuned Qwen3 1.7B model, and written rules do most of the reading. This page
explains why.

## The problem with the 8B

The 8B was a 5.03 GB download. That was the main obstacle to installing the app
on another computer. The 1.7B is 1.83 GB.

|                       | Tuned 8B (removed)            | Tuned 1.7B (now the default) |
|-----------------------|-------------------------------|------------------------------|
| Parameters            | about 8.2 billion             | about 1.7 billion            |
| Download              | 5.03 GB (4-bit)               | 1.83 GB (8-bit)              |
| Fits on an 8 GB card  | not measured                  | yes, fully (measured)        |
| Time per referral     | not measured on this test     | about 1 to 1.5 seconds       |
| Thinking              | off                           | off                          |
| Instructions sent     | long prompt in three layers   | one short prompt             |
| How it was tuned      | QLoRA on a 4-bit copy, rank 4 | LoRA at 16-bit, rank 16      |
| Text per request      | 2,000 characters, 24 lines    | 2,400 characters, 24 lines   |

## Why a small model is enough: the rules took over most of the work

The model's job shrank before the model did. On 2 December 2026 the app became
rules first:

1. Rules read labelled lines, letter headers, sign-offs and packed fax lines.
   On the test set the rules alone get 204 of 242 details right and none wrong.
2. The model is shown only the lines the rules could not read, at most 24 at a time.
3. The model may only fill blanks. It cannot overwrite a value the rules found.
4. Every value the model returns must appear word for word on the line it cites,
   or it is dropped.

So the model does a narrow copying task on a few lines, not a whole-document
reading task. A narrow task is what a small model can be trained to do well.

More rules also make the app safer and cheaper to run:

- A rule gives the same answer every time and can be tested.
- A rule needs no graphics card. **Rules only, no AI** works on any PC.
- Every rule added removes lines from the model's share, so the model matters
  less with each one.
- Because of step 4, a weaker model costs blanks for staff to fill, not wrong values.

## What was measured

Same test for every row: 25 fictional text referrals, 242 details, run through
the app's own pipeline. Ranges are 95% Wilson intervals.

| Run                                      | Right | Wrong | Blank | Accuracy             |
|------------------------------------------|------:|------:|------:|----------------------|
| Rules only                               | 198   | 0     | 44    | 81.8% (76.5 to 86.2) |
| Rules + untuned 1.7B, long prompt        | 210   | 1     | 31    | 86.8% (81.9 to 90.5) |
| Rules + untuned 1.7B, short prompt       | 206   | 2     | 34    | 85.1% (80.1 to 89.1) |
| Rules + tuned 1.7B, 8-bit                | 215   | 0     | 27    | 88.8% (84.3 to 92.2) |
| Rules + tuned 1.7B, 4-bit                | 214   | 1     | 27    | 88.4% (83.8 to 91.9) |
| Rules only, with the letter-address rule | 204   | 0     | 38    | 84.3% (79.2 to 88.3) |
| **Rules + tuned 1.7B, 8-bit, with that rule (the app today)** | **221** | **0** | **21** | **91.3% (87.1 to 94.3)** |

### Without tuning

The untuned 1.7B already helps a little: 8 to 12 more details right than rules
alone. It also does harm. It gave 1 or 2 wrong values, and it turned 4 details
the rules had right into blanks (9 with the long prompt), mostly by reporting a
second patient name that the app then treats as a conflict. With the long prompt
it was also much slower in the one run measured, though that run shared the
graphics card with another job for part of the time.

### With tuning

Against the untuned model on the same short prompt, the tuned 8-bit model gained
10 details and lost 1 (exact McNemar test, p = 0.012):

- Wrong values: 2 to 0.
- Details the rules had right that the model run spoiled: 4 to 0.
- Requested priority: 15 right to 20 of 20. Patient name: 20 to 24.
- No gain on date of birth, referral date or requested specialty.

Against rules alone it gained 17 and lost 0 (p = 0.00002).

### A gap closed with a rule, not with more training

Tuning left one gap: the patient's address on a bare line under a letter's "RE:"
line. That was fixed with one written rule, which took the score from 215 to 221.
This is the pattern the project now follows: when the model misses a layout, add
a rule for it where one can be written.

Still blank today: referral date 8, date of birth 6, requested specialty 6,
patient name 1.

## How the 1.7B was tuned

- Base: Qwen/Qwen3-1.7B at 16-bit, no quantisation. Plain LoRA, rank 16, all linear layers.
- Data: 2,482 training and 241 validation requests, captured from the app's own
  request code on 2,000 generated fictional referrals. No teacher model.
- Training: 2 passes, 137 minutes on an RTX 4070 Laptop (8 GB).
- Export: adapter merged, converted to GGUF with llama.cpp, quantised to 8-bit.
- The 25 test referrals were not used for training or for choosing the checkpoint.

## Could the model be smaller still

Probably, and it is worth testing. The reasons to expect it:

- The rules do most of the work, and they improve with each rule added.
- The checks catch a model that invents values, so a weaker model costs blanks,
  not errors.
- Going from 8-bit to 4-bit (1.83 GB to 1.1 GB) cost one detail on this test.

Nothing smaller than 1.7B has been trained or scored yet, so this is an
expectation, not a result.

## Limits

- **The 8B was never scored on this test.** There is no measured accuracy
  comparison between the 8B and the 1.7B. This page shows that the 1.7B is good
  on this test, not that it equals the 8B.
- All documents are synthetic. Nothing here shows accuracy on real referrals,
  scans or handwriting.
- 242 details is a small test. The ranges for the model runs overlap; differences
  of a few details are noise.
- The rules, including the letter-address rule, were written while looking at
  these 25 referrals, so the rules' share of every score is optimistic.

Saved score files are in [research](../research). See also
[MODEL_CARD.md](../MODEL_CARD.md).
