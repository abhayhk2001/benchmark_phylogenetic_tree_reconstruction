# D3 cohort loading

The v2 loader applies the existing count, purity, integer copy-number, and region rules.
The preliminary audit uses positive-depth and purity checks. The cohort loader also checks
supported autosomal loci and unique segments. Cases and individual observations stay under ignored paths.

| Accounting item | Count |
| --- | ---: |
| Patients meeting the preliminary audit | 169 |
| Patients retained by the full loader | 169 |
| v2 canonical tumours written | 169 |
| Tumours beyond one per included patient | 0 |
| Included outside the preliminary screen | 0 |

## Patient exclusions after the preliminary screen

| Reason | Count |
| --- | ---: |
| ambiguous scna join | 0 |
| insufficient supported loci | 0 |

## Tumour eligibility

| Reason | Count |
| --- | ---: |
| eligible | 169 |
| fewer than minimum regions | 263 |

## Region eligibility

| Reason | Count |
| --- | ---: |
| eligible | 1428 |
| insufficient supported loci | 125 |
