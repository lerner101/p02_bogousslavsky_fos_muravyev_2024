# Table 9 and Table 10 (column 6, Panel B): ours vs the paper

Acceptance rule (src/replication_scorecard.py, fixed before results): same sign and within a factor of 3 of the paper; when the paper's |t| < 1.96, ours passes if it has the same sign or is also insignificant.

## Inputs built for these exhibits

### Training samples

| sample | ours | paper | overlap with the authors' sample (posted-ITI blanks) |
|---|---|---|---|
| insider, 2007-2012 | 381,659 rows, 45.8% trade days, 33,915 buy / 142,511 sell days | 779,007 rows (1993-2012), 44% trade days, 95,464 buy / 260,366 sell days | recall 92%, precision 53% (strict CMP rule: recall 20%) |
| short spikes, 6/2006-12/2010 | 283,152 rows from 100,000 drawn spikes | 216,979 rows from 100,000 spikes | 79% of the authors' days lie in our full spike +/-1 set (the 100k draw is random, so the drawn-sample overlap is 24%) |

### Reduced-feature ITIs (32 CRSP + Intraday Indicator features)

| model | training rows | positive share | OOF ROC AUC | corr. with posted ITI (yearly / daily cross-section) |
|---|---|---|---|---|
| 13D | 82,003 | 0.366 | 0.630 | 0.49 / 0.49 |
| patient | 53,523 | 0.322 | 0.604 | 0.39 / 0.38 |
| impatient | 28,480 | 0.450 | 0.638 | 0.65 / 0.65 |
| insider | 362,164 | 0.457 | 0.575 | 0.25 / 0.22 |
| insider_buy | 71,990 | 0.431 | 0.546 | not posted |
| insider_sell | 297,576 | 0.458 | 0.582 | not posted |
| short | 268,822 | 0.462 | 0.567 | 0.67 / 0.65 |

Paper Table IA.6 OOF ROC AUC for the 41-feature ITI(13D): 0.708.

## Results

### Table 9 (primary specification)

| column | variable | ours (t) | paper (t) | ratio | status |
|---|---|---|---|---|---|
| 1 | ITI(patient) | 0.175 (2.13) | 0.104 (2.13) | 1.69 | pass |
| 1 | ITI(impatient) | 0.305 (5.34) | 0.330 (5.73) | 0.92 | pass |
| 1 | PIN | 0.0079 (0.52) | 0.0150 (0.84) | 0.53 | pass |
| 1 | APIN | 0.0301 (2.77) | 0.0130 (0.94) | 2.31 | pass |
| 1 | GPIN | -0.0250 (-2.47) | -0.0210 (-1.73) | 1.19 | pass |
| 1 | OWR | -0.0488 (-1.54) | 0.0010 (0.03) | -48.80 | pass |
| 2 | ITI(patient) | 0.376 (2.95) | 0.0620 (0.99) | 6.07 | pass |
| 2 | ITI(impatient) | 0.304 (3.79) | 0.386 (5.95) | 0.79 | pass |
| 2 | PIN | 0.0354 (1.34) | 0.0440 (1.34) | 0.80 | pass |
| 2 | APIN | -0.0035 (-0.23) | 0.0530 (2.46) | -0.07 | fail |
| 2 | GPIN | 0.0152 (1.11) | 0.0050 (0.28) | 3.03 | pass |
| 2 | OWR | 0.0083 (0.19) | 0.0680 (1.14) | 0.12 | pass |
| 3 | ITI(patient) | -0.0179 (-1.71) | -0.0150 (-1.77) | 1.20 | pass |
| 3 | ITI(impatient) | 0.0381 (2.66) | 0.0810 (8.32) | 0.47 | pass |
| 3 | ITI(insider) | 0.910 (30.84) | 0.184 (12.01) | 4.94 | fail |
| 3 | PIN | -0.0148 (-3.27) | -0.0010 (-0.27) | 14.76 | pass |
| 3 | APIN | 0.0070 (2.26) | 0.0100 (3.97) | 0.70 | pass |
| 3 | GPIN | 0.0049 (1.65) | -0.0020 (-0.63) | -2.44 | pass |
| 3 | OWR | -0.0029 (-0.38) | 0.0020 (0.50) | -1.43 | pass |
| 4 | ITI(patient) | 0.0244 (2.08) | 0.0180 (1.24) | 1.36 | pass |
| 4 | ITI(impatient) | 0.0971 (6.06) | 0.127 (6.78) | 0.76 | pass |
| 4 | ITI(short) | 0.517 (13.75) | 0.320 (9.64) | 1.62 | pass |
| 4 | PIN | 0.0006 (0.11) | 0.0050 (0.73) | 0.11 | pass |
| 4 | APIN | 0.0054 (1.58) | 0.0140 (3.29) | 0.38 | pass |
| 4 | GPIN | 0.0032 (0.95) | -0.0010 (-0.16) | -3.22 | pass |
| 4 | OWR | 0.0019 (0.30) | 0.0140 (1.68) | 0.13 | pass |

24/26 within tolerance. BCL is not publicly available and is not replicated.

| | (1) | (2) | (3) | (4) |
|---|---|---|---|---|
| Adj. R2 | 0.0365 (paper 0.0391) | 0.0352 (paper 0.0575) | 0.0156 (paper 0.0042) | 0.0146 (paper 0.0109) |
| Adj. R2 ITI(x) | 0.0230 (paper 0.0173) | 0.0281 (paper 0.0430) | 0.0155 (paper 0.0023) | 0.0131 (paper 0.0081) |
| Obs. | 9,332 (paper 6,250) | 4,717 (paper 2,979) | 122,528 (paper 199,109) | 93,164 (paper 71,243) |
| Positive share | 0.3304 | 0.4458 | 0.4424 | 0.4631 |

### Table 9 sensitivity: all reduced

| column | variable | ours (t) | paper (t) | ratio | status |
|---|---|---|---|---|---|
| 1 | ITI(patient) | 0.175 (2.13) | 0.104 (2.13) | 1.69 | pass |
| 1 | ITI(impatient) | 0.305 (5.34) | 0.330 (5.73) | 0.92 | pass |
| 1 | PIN | 0.0079 (0.52) | 0.0150 (0.84) | 0.53 | pass |
| 1 | APIN | 0.0301 (2.77) | 0.0130 (0.94) | 2.31 | pass |
| 1 | GPIN | -0.0250 (-2.47) | -0.0210 (-1.73) | 1.19 | pass |
| 1 | OWR | -0.0488 (-1.54) | 0.0010 (0.03) | -48.80 | pass |
| 2 | ITI(patient) | 0.376 (2.95) | 0.0620 (0.99) | 6.07 | pass |
| 2 | ITI(impatient) | 0.304 (3.79) | 0.386 (5.95) | 0.79 | pass |
| 2 | PIN | 0.0354 (1.34) | 0.0440 (1.34) | 0.80 | pass |
| 2 | APIN | -0.0035 (-0.23) | 0.0530 (2.46) | -0.07 | fail |
| 2 | GPIN | 0.0152 (1.11) | 0.0050 (0.28) | 3.03 | pass |
| 2 | OWR | 0.0083 (0.19) | 0.0680 (1.14) | 0.12 | pass |
| 3 | ITI(patient) | -0.0009 (-0.04) | -0.0150 (-1.77) | 0.06 | pass |
| 3 | ITI(impatient) | 0.0509 (2.72) | 0.0810 (8.32) | 0.63 | pass |
| 3 | ITI(insider) | 0.903 (30.26) | 0.184 (12.01) | 4.91 | fail |
| 3 | PIN | -0.0148 (-3.28) | -0.0010 (-0.27) | 14.85 | pass |
| 3 | APIN | 0.0066 (2.15) | 0.0100 (3.97) | 0.66 | pass |
| 3 | GPIN | 0.0054 (1.81) | -0.0020 (-0.63) | -2.68 | pass |
| 3 | OWR | -0.0034 (-0.46) | 0.0020 (0.50) | -1.70 | pass |
| 4 | ITI(patient) | 0.102 (3.87) | 0.0180 (1.24) | 5.66 | pass |
| 4 | ITI(impatient) | 0.0944 (4.53) | 0.127 (6.78) | 0.74 | pass |
| 4 | ITI(short) | 0.484 (12.55) | 0.320 (9.64) | 1.51 | pass |
| 4 | PIN | 0.0010 (0.19) | 0.0050 (0.73) | 0.20 | pass |
| 4 | APIN | 0.0050 (1.49) | 0.0140 (3.29) | 0.36 | pass |
| 4 | GPIN | 0.0031 (0.94) | -0.0010 (-0.16) | -3.14 | pass |
| 4 | OWR | 0.0021 (0.33) | 0.0140 (1.68) | 0.15 | pass |

24/26 within tolerance.

### Table 9 sensitivity: posted, outside authors' sample

| column | variable | ours (t) | paper (t) | ratio | status |
|---|---|---|---|---|---|
| 3 | ITI(patient) | -0.0173 (-1.16) | -0.0150 (-1.77) | 1.15 | pass |
| 3 | ITI(impatient) | 0.0991 (4.90) | 0.0810 (8.32) | 1.22 | pass |
| 3 | ITI(insider) | 0.0850 (6.90) | 0.184 (12.01) | 0.46 | pass |
| 3 | PIN | 0.0067 (1.07) | -0.0010 (-0.27) | -6.71 | pass |
| 3 | APIN | 0.0194 (4.50) | 0.0100 (3.97) | 1.94 | pass |
| 3 | GPIN | 0.0122 (2.82) | -0.0020 (-0.63) | -6.12 | fail |
| 3 | OWR | -0.0033 (-0.38) | 0.0020 (0.50) | -1.63 | pass |
| 4 | ITI(patient) | 0.0252 (1.91) | 0.0180 (1.24) | 1.40 | pass |
| 4 | ITI(impatient) | 0.0924 (5.25) | 0.127 (6.78) | 0.73 | pass |
| 4 | ITI(short) | 0.498 (13.88) | 0.320 (9.64) | 1.55 | pass |
| 4 | PIN | 0.0019 (0.33) | 0.0050 (0.73) | 0.39 | pass |
| 4 | APIN | 0.0042 (1.10) | 0.0140 (3.29) | 0.30 | fail |
| 4 | GPIN | 0.0049 (1.29) | -0.0010 (-0.16) | -4.87 | pass |
| 4 | OWR | 0.0036 (0.49) | 0.0140 (1.68) | 0.25 | pass |

12/14 within tolerance.

### Table 10 Panel (a), column 6

| column | variable | ours (t) | paper (t) | ratio | status |
|---|---|---|---|---|---|
| 6 | ITI(13D) | 0.0111 (3.36) | 0.0096 (4.06) | 1.16 | pass |
| 6 | ITI(insider) | 0.0038 (1.53) | 0.0092 (4.96) | 0.41 | pass |
| 6 | ITI(short) | -0.0299 (-3.54) | 0.0036 (0.60) | -8.30 | fail |
| 6 | ITI(patient) | -0.0043 (-1.25) | -0.0049 (-1.82) | 0.88 | pass |
| 6 | ITI(impatient) | 0.0113 (2.53) | 0.0177 (4.67) | 0.64 | pass |
| 6 | PIN | -0.0136 (-2.08) | 0.0019 (0.35) | -7.16 | fail |

4/6 within tolerance.

| | (5) | (6) |
|---|---|---|
| Obs. | 1,889,650 | 886,507 |
| R2 (within) | 0.0005 | 0.0007 |

### Table 10 Panel (b)

| column | variable | ours (t) | paper (t) | ratio | status |
|---|---|---|---|---|---|
| 1 | ITI(insider, buy) | 0.0088 (1.53) | 0.0120 (2.91) | 0.74 | pass |
| 2 | ITI(insider, sell) | 0.0040 (0.80) | -0.0065 (-1.62) | -0.62 | pass |
| 3 | ITI(insider, buy) | 0.0085 (1.30) | 0.0112 (3.45) | 0.76 | pass |
| 3 | ITI(insider, sell) | 0.0005 (0.08) | -0.0018 (-0.60) | -0.26 | pass |
| 4 | ITI(insider, buy) | 0.0218 (4.08) | 0.0070 (3.46) | 3.11 | fail |
| 4 | ITI(insider, sell) | 0.0080 (1.78) | 0.0029 (1.35) | 2.77 | pass |

5/6 within tolerance.

Column 3 test of equal buy and sell coefficients: p = 0.444 (paper: about 0.02).

| | (1) | (2) | (3) | (4) |
|---|---|---|---|---|
| Obs. | 1,864,521 | 1,864,521 | 1,864,521 | 1,864,521 |
| R2 (within) | 0.0000 | 0.0000 | 0.0000 | 0.0004 |

**Overall: 33/38 comparisons within tolerance.**

## Why our estimates may differ from the paper

1. **Shorter, later sample.** Table 9 uses NYSE 2005-2012 (insiders 2007-2012) against the paper's 1994-2012; Table 10 column 6 uses 2005-2011 against 1993-2010. Annual PIN predicts returns *negatively* in our window, and ITI(short) turns significantly negative once PIN is added. These may be period effects; without pre-2005 data we cannot test that directly.
2. **Reduced features.** The posted ITIs are blank on the authors' own training days, so Table 9's trained-on measures and Panel B's buy/sell ITIs are our models on 32 CRSP + Intraday Indicator features (the 41-feature set needs supplemental TAQ that exists only around 13D events). OOF ROC AUC is 0.630 for ITI_r(13D) against the paper's 0.708, so every reduced ITI is a noisier version of the authors' measure, which attenuates return-predictability coefficients.
3. **Score scale in Table 9.** A coefficient on an ITI depends on the ITI's spread. Our out-of-fold ITI_r(insider) is a probability fitted to this exact label and sample (SD 0.07, against 0.16 for the posted ITI(insider)), so its slope is near one (0.91 against 0.18). Per within-stock SD the effect is about 2x the paper's. Using the posted ITI(insider) on our sample days the authors did not train on gives 0.085 (t = 6.9), within tolerance.
4. **Rebuilt labels.** Insider days use non-routine trades including unclassified insiders, which matches the authors' input (recall 92% of their sample, against 20% for CMP's strict rule), but our sample is broader (precision 53%). Our 13D windows include events outside the authors' sample, so Table 9 columns 1-2 have more observations than the paper's. The short sample is a different random draw of 100,000 spikes.
5. **Few insider purchases.** Our 2007-2012 buy sample has 33,915 purchase days (paper 1993-2012: 95,464), so ITI_r(insider, buy) is weak (OOF AUC 0.546). Panel B keeps the paper's ordering (buy > sell) but lacks the power to reject equal coefficients.
6. **Control definitions.** Depth is IID time-weighted best depth in shares; the spread control in Table 10 is the prior month's mean; lambda is WRDS TSignSqrtDVol1 x 1000; controls are winsorized at 0.05%/99.95% (the authors' Table 10 code uses 0.5%/99.5%). BCL is not public, so the other PIN coefficients are estimated without it.
7. **Mixed vintages in Table 9 columns 3-4.** ITI(patient) and ITI(impatient) there are the posted scores (not blank on insider/short days), next to our reduced ITI(insider)/ITI(short); the 'all reduced' sensitivity gives the same conclusions.

