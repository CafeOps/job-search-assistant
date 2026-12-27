# Story bank

Format and prompts: docs/04-story-bank.md. Told by John 2027-01-17. Figures and resume use settled 2027-01-20.

## Depot reporting
- When / where: Lakeshore Logistics, Feb 2024.
- Situation: Operations assembled the depot report from separate exports, which took time from checking exceptions.
- Their part: "I wrote the SQL, built the Power BI report and compared it with the existing workbook. I timed my preparation work before and after."
- Result: Saved 6.5 preparation hours per week (N01, measured) across 14 depots (N02, measured scope).
- Proof: Preparation log, depot roster, report sign-off.
- Who else was involved: Operations reporting manager (approved definitions), depot coordinators (checked sample totals).
- Lanes: SQL analysis / reporting automation / operations
- Use on resume: yes. Approved wording: "Built a SQL and Power BI depot report that saved 6.5 preparation hours per week across 14 depots."

## Clearer scorecards
- When / where: Lakeshore Logistics, Oct 2024, with a follow-up review in Nov 2024.
- Situation: Similar labels described different delivery measures, so staff kept asking which to use.
- Their part: "I reviewed the questions, traced each measure to its SQL definition and rewrote the labels and notes."
- Result: 31% drop in repeated dashboard questions (N03, estimated).
- Proof: Scorecard change record, support-thread comparison.
- Who else was involved: Operations reporting manager (approved the definitions and wording), depot supervisors (tested the new labels).
- Lanes: metric definitions / stakeholder communication / dashboard design
- Use on resume: yes, with "estimated" kept. Approved wording: "Rewrote scorecard labels and definitions, with an estimated 31% drop in repeated dashboard questions."

## Dashboard ownership
- When / where: Lakeshore Logistics, May 2025.
- Situation: Report users had no reliable place to find dashboard owners or refresh checks.
- Their part: "I built the register, wrote the metric definitions and checked the owner and refresh details with each report owner."
- Result: Owners, refresh checks and definitions documented for 11 dashboards (N04, measured scope). No incident or adoption claim.
- Proof: Dashboard register, manager approval.
- Who else was involved: Report owners (verified their entries), analytics manager (approved the register).
- Lanes: reporting governance / documentation / Power BI
- Use on resume: yes. Approved wording: "Documented owners, refresh checks and metric definitions for 11 Power BI dashboards used by operations."

## Remittance reconciliation
- When / where: Westbrook Health Partners, Nov 2022.
- Situation: Finance needed a repeatable way to compare remittance records with ledger entries and isolate unmatched ones.
- Their part: "I wrote the SQL checks and exception output, then checked the validation batch against the ledger."
- Result: 94.2% of records matched in the validation batch (N05, measured). The rest went to finance for review.
- Proof: Validation summary, approved mapping notes.
- Who else was involved: Finance analyst (owned the accounting mappings, supplied and approved the rules), reporting manager (reviewed the SQL).
- Lanes: SQL validation / reconciliation / finance reporting
- Use on resume: yes. Approved wording: "Built SQL reconciliation checks with a 94.2% match rate between remittance records and the finance ledger."

## Weekly report distribution
- When / where: Westbrook Health Partners, Jan 2023.
- Situation: Weekly finance reports needed manual workbook assembly and separate distribution steps.
- Their part: "I built the Power Query refresh steps, standardized the output tabs and configured distribution through the reporting portal."
- Result: Saved 4 analyst hours per week (N06, estimated).
- Proof: Reporting checklist, John's account.
- Who else was involved: Finance recipients (checked the outputs), portal administrator (approved the distribution schedule).
- Lanes: Excel / reporting automation / report delivery
- Use on resume: yes, with "estimated" kept. Approved wording: "Automated weekly report assembly and distribution in Excel, saving an estimated 4 hours per week."

## Shipment record checks
- When / where: Lakeshore Logistics, Jun 2024.
- Situation: Missing shipment records from one depot made the morning scorecard look worse than it was, and nobody saw it until managers asked.
- Their part: "I wrote SQL checks that run before the refresh and list depots with no records that day, so I can chase them before the scorecard goes out."
- Result: Scope only. No count of prevented errors is claimed.
- Proof: SQL check script, refresh runbook.
- Who else was involved: Depot coordinators resend missing files when the check flags them.
- Lanes: data quality / SQL / operations
- Use on resume: yes. Approved wording: "Built SQL checks that flag missing depot shipment records before the morning scorecard refresh."

## Scorecard training
- When / where: Lakeshore Logistics, Nov 2024.
- Situation: After the labels changed, supervisors still sent questions to five different people.
- Their part: "I ran short sessions on reading the scorecard and set up one shared channel for metric questions."
- Result: Trained 9 operations supervisors (N08, measured).
- Proof: Session sign-in sheet.
- Who else was involved: Operations reporting manager (booked the sessions).
- Lanes: stakeholder communication / training
- Use on resume: yes. Approved wording: "Trained 9 operations supervisors to read the scorecard and send metric questions to one shared channel."

## Depot cutoff-date review
- When / where: Lakeshore Logistics, Mar 2025.
- Situation: Finance and operations reported different depot totals for the same week.
- Their part: "I compared the SQL behind 6 reports, found they used different cutoff dates and wrote one shared definition."
- Result: 6 reports moved to one cutoff definition (N10, measured).
- Proof: Definition note, finance approval.
- Who else was involved: Finance manager (approved the definition), report owners (made their own changes).
- Lanes: metric definitions / root cause / cross-team work
- Use on resume: yes, in Projects. Approved wording: "Cutoff-date review: Found why 6 depot reports disagreed and set one shared cutoff definition."

## Month-end summary rebuild
- When / where: Westbrook Health Partners, Sep 2022.
- Situation: The month-end remittance summary was assembled by hand from several workbooks.
- Their part: "I rebuilt it in Power Query so the sources load in one refresh. I counted the manual steps before and after."
- Result: Manual copy-and-paste steps cut from 12 to 3 (N09, measured).
- Proof: Before-and-after procedure notes.
- Who else was involved: Finance supervisor (reviewed the first two month-ends).
- Lanes: reporting automation / Power Query / finance
- Use on resume: yes. Approved wording: "Rebuilt the month-end remittance summary in Power Query, cutting manual steps from 12 to 3."

## Weekly export check
- When / where: Lakeshore Logistics, Sep 2025.
- Situation: Depot exports sometimes arrived with missing or doubled rows, found only after a report looked wrong.
- Their part: "I wrote a small pandas script that I run on each export before I load it."
- Result: Missing and duplicated rows are flagged before loading. No time or error figure was measured.
- Proof: The script and its change notes.
- Who else was involved: Nobody. A local check John runs himself, not a production pipeline.
- Lanes: data validation / scripting (basic)
- Use on resume: yes, under Projects. Approved wording: "A pandas script that flags missing or duplicated rows in each depot export."

## Duplicate-charge review
- When / where: Lakeshore Logistics, Aug 2026.
- Situation: A reconciliation check found possible repeated freight charges. Finance and vendor review had to decide whether they were duplicates.
- Their part: "I wrote the exception query, removed obvious false matches and prepared an annualized exposure estimate. I handed the cases to finance."
- Result: Identified $84,000 CAD in possible annual duplicate charges (N07, identified, not realized). No refund, recovery or booked saving is confirmed.
- Proof: Exception workbook, finance-review note.
- Who else was involved: Accounts payable (owns validation and vendor follow-up). John did not negotiate refunds or make accounting entries.
- Lanes: exception analysis / financial controls / judgment
- Use on resume: interview only. The finding is unresolved and sensitive. Discuss the method without naming vendors or sharing records. Never describe the amount as money saved.
