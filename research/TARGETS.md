# Validation targets (locked before any test-set evaluation)

These validation goals are set before any test-set evaluation. Commit this file before
running or reporting test-set metrics.

- Validation baselines:
  - Rules: PR-AUC `0.001087`; recall at 0.1% alerts `0.093%`; recall at 0.5% alerts `0.278%`.
  - Two-column model: PR-AUC `0.023453`; recall at 0.1% alerts `4.903%`; recall at 0.5% alerts `18.039%`.
- Validation targets for a future model:
  - PR-AUC: `>= 0.025`, a lift over the two-column model baseline.
  - Recall at 0.1% alert rate: `>= 5.5%`, above the two-column model baseline.
  - Recall at 0.5% alert rate: `>= 20%`, above the two-column model baseline.
