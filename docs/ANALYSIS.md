# Nigeria's primary care gap: what to fix first, and where

**Author:** Olumayowa · Health data analytics · Akure, Nigeria
**Stack:** PostgreSQL 16 (11 SQL layers, 40 data-quality tests), Power BI with Deneb, Python only for export
**Data:** real, public and reproducible. Sources are listed at the end. Nothing in this analysis is simulated, except one explicitly labelled sensitivity test.

---

## 1. Decision summary

A state health ministry or a BHCPF programme manager has ₦1bn for primary health centres (PHCs) this year. This analysis answers three questions for them.

| Question | Answer | Evidence |
|---|---|---|
| **What should the money fix?** | Facility **readiness** (power, operating status, services), not PHC numbers. | Across 37 states, readiness tracks skilled birth attendance with r = 0.70 (95% CI 0.48 to 0.83, p < 0.001). The link survives the North/South split (partial r = 0.47, p = 0.004). People per PHC shows no link at all (r = 0.08, p = 0.64). |
| **Where?** | Start with **63 robust-priority LGAs**: 22 in Jigawa, 10 in Borno, 8 in Akwa Ibom, 6 in Kano, 5 in Sokoto. | These LGAs stay in the worst-served fifth in at least 90% of 1,000 re-weightings of the gap index. The ranking as a whole is stable: median Spearman ρ = 0.94, and 91% of LGAs keep their fifth. |
| **Does the funding rule matter?** | Yes. Need-ranking puts **98%** of the people it reaches in robust-priority LGAs. Every alternative rule manages 35% to 42%. | Maximising reach would add 59% more people, mostly in better-served urban wards. Splitting the budget by population or equally across states reaches 28% to 29% fewer people *and* targets worse. Those two rules are dominated: no budget level makes them the better choice. |

**Recommended actions for the worst-served fifth (155 LGAs, 47.9m people):**
- **Upgrade readiness** in 61 LGAs (17.0m people). 31 of them are robust priority, for example Garki, Roni and Jahun in Jigawa, and Bodinga in Sokoto.
- **Extend coverage** in 33 LGAs (13.6m people): add PHCs or outreach. These LGAs have more than 10,000 people per PHC, or more than 10% of residents live in wards with no PHC. Examples are Gumel and Hadejia in Jigawa, and Magumeri, Kukawa and Gubio in Borno.
- **Power the PHCs** in 39 LGAs (9.6m people): at least 60% of their PHCs sit in wards with no night-time light. Examples are Abadam and Guzamala in Borno, and Oruk Anam and Etinan in Akwa Ibom.
- **Demand-side outreach** in 7 LGAs (3.4m people): supply looks adequate, yet the state's skilled birth rate is below 35%.

## 2. What the data shows

### 2.1 Progress is real but uneven (NDHS 2013 → 2023/24)
- Nationally, skilled birth attendance rose from 40.2% to 45.7%, and basic vaccination from 25.3% to 39.4%. Over the same period zero-dose children went *up*, from 20.7% to 30.9%. Under-5 mortality fell from 128 to 110 per 1,000.
- Skilled birth fell clearly (by more than 10 points) in **Kwara (−23.8), Adamawa (−14.3) and Kogi (−10.4)**. Six more states moved by less than 2 points. Because state survey estimates carry several points of sampling error, the analysis only labels a move of 10 points or more as a change.

### 2.2 Readiness, not density, moves with outcomes
| Driver (state level) | Skilled birth r [95% CI] | Partial r (North/South held fixed) |
|---|---|---|
| Average PHC readiness | **0.70** [0.48, 0.83] | **0.47** (p = 0.004) |
| PHCs in dark wards | −0.51 [−0.72, −0.23] | −0.28 (p = 0.10) |
| People without a PHC | 0.13 [−0.20, 0.44] | 0.04 |
| People per PHC | 0.08 [−0.25, 0.40] | −0.03 |

Readiness is also linked to lower under-5 mortality (r = −0.61, partial −0.36, p = 0.03) and to fewer zero-dose children (r = −0.50). The power links weaken once the North/South split is removed. Part of the power signal is therefore regional. It also overlaps with readiness, because power contributes 25 of readiness's 100 points.

### 2.3 Access is concentrated
The PHC access Gini across 774 LGAs is **0.35**. The worst-served 20% of Nigerians share **6%** of PHCs, and the worst-served half share 26%.

### 2.4 Where readiness points are lost
Power is the weakest component: the average PHC scores 9.7 of 25 points. Operating status comes next, at 23.2 of 35, because 49% of facilities have no confirmed functional status. Service scope (16.2 of 20) is the least of the problem.

## 3. Methods

| Step | Technique (SQL file) |
|---|---|
| Cleaning | Name harmonisation, repair of 167 column-shifted ward rows, LGA-based state inference, duplicate-point flags (`03`) |
| Model | Star schema: facility, ward and state-outcome facts with conformed dimensions (`04`, `09`) |
| Readiness score | Status 35 + power 25 + scope 20 + verified location 10 + public/BHCPF-eligible 10 (`05`) |
| LGA gap index | Weighted percentile ranks: density 0.30, unserved 0.20, readiness 0.25, birth gap 0.15, U5MR 0.10 (`05`) |
| Allocation | Greedy running-total allocation with `SUM() OVER`, at a ₦3.2m/yr BHCPF unit cost (`06`) |
| Associations | `corr`, `regr_slope`, `regr_r2`; Fisher-z CI with `atanh`/`tanh`; p from `erfc`; partial correlation (`10`) |
| Inequality | Lorenz curve with window running sums; Gini by trapezoid rule (`10`) |
| Robustness | 1,000 Monte Carlo draws with seed fixed, log-normal weight noise from Box-Muller, re-rank with `rank() OVER (PARTITION BY draw)`, then percentile intervals (`10`) |
| Counterfactuals | Four allocation rules on identical candidates, compared on reach, targeting, states and LGAs (`10`) |
| Actions | Transparent threshold rules, with the worst percentile as tie-break (`10`) |
| Quality | 40 automated tests (31 pass, 9 documented warnings), for example that the Lorenz curve ends at (1,1) and that no rule overspends (`07`, `09`, `10`) |

## 4. Limits (read before acting)
- **Ecological and cross-sectional.** The associations are across 37 states, so they show where to look, not what causes what. Supply is measured in 2025 and outcomes in 2023/24.
- **State outcomes are applied to every LGA in a state.** No LGA-level survey estimate exists. This is one reason Jigawa (27 LGAs, weak outcomes) dominates the robust list. Within-state priorities rest on the facility and population data alone.
- **Readiness is a registry proxy.** It is built from status, power, services, location and ownership. It does not observe staff, drugs or cold chain. The NMIS facility census is the planned next layer.
- **"Dark ward"** measures night-time light where people live, not a facility's own power supply.
- **Reach** shares each ward's population equally across its PHCs. It is a coverage estimate, not a health-impact or lives-saved figure.
- **State survey sampling error** is not published in the DHS API. That is why trend calls use a 10-point threshold rather than significance tests.

## 5. Sources
GRID3 NGA Health Facilities v4.0 (CC BY 4.0); Kemabonta (2026) ward population 2025 and VIIRS electricity access (CC BY-SA 4.0); NDHS 2013, 2018 and 2023-24 via the DHS Program API; UN IGME and WHO/UNICEF WUENIC via World Bank WDI (CC BY 4.0); FGN/NPHCDA BHCPF grant announcement (April 2025).
