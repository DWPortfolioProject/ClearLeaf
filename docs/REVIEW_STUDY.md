# Human review-time study

The 25% time reduction target is not measured by model latency or a synthetic test suite.

Recruit a reviewer for a timed synthetic-data comparison. Use at least 20 matched pairs of independently authored referrals. In each pair, randomly assign one case to manual review and the other to assisted review. Alternate condition order; never show the same case to the reviewer twice. Include missing fields, conflicts, and complete referrals in each condition.

Give both conditions the same administrative policy, source documents, and simulated prior-referral records. Include OCR/model waiting time when the assisted reviewer initiates processing. If you also measure active staff time with preprocessed packets, report that separately from end-to-end elapsed time.

Record case ID, condition, reviewer ID, elapsed seconds, incorrect final fields, unresolved missed issues, and correction count. Start timing when the reviewer opens the source; stop when the final reviewed output is saved. The app's recorded review duration is convenience telemetry, not a controlled study measurement (idle time and case switching can affect it).

Compare median time per condition, report the full distribution, sample size, and final-output error rate. A speed improvement with worse final accuracy is not a successful result. Report uncertainty and reviewer experience. Keep all study cases synthetic.


## Expanded office pilot

Recruit at least three medical assistants or referral coordinators. Each reviewer completes 20 matched case pairs, with one case per pair assigned to manual intake and the other to assisted intake. Use distinct but difficulty-matched cases, counterbalance order, and never show the same case twice. Record end-to-end elapsed time including OCR/model waiting, final field errors, missed required issues, corrections, and reviewer experience. Do not confuse saved-case time with a controlled study. Use only synthetic or appropriately de-identified material.

The study has not been run. Recruit participants and obtain any required organizational authorization before a real-office exercise. A 25% median improvement with no increase in errors is the project target, not a current result.
