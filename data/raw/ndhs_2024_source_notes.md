# NDHS 2023-24 state indicators: provenance

Source: National Population Commission (NPC) [Nigeria] and ICF. 2025. *Nigeria Demographic and Health Survey 2023-24: Key Indicators Report* (DHS Program PR157), and *Key Findings* (SR294).
https://dhsprogram.com/publications/publication-PR157-Preliminary-Reports-Key-Indicators-Reports.cfm

| Column | Table | Definition |
|---|---|---|
| anc4_pct | PR157 Table 12 | Women with a live birth/stillbirth in the 2 years before the survey who had 4+ ANC visits |
| skilled_birth_pct | PR157 Table 12 | Births assisted by a skilled provider |
| facility_delivery_pct | PR157 Table 12 | Births delivered in a health facility |
| nmr_10yr, imr_10yr, u5mr_10yr | PR157 Table 11 | Ten-year neonatal, infant and under-5 mortality per 1,000 live births |
| basic_vacc_pct | PR157 Table 15 (one decimal); SR294 state chart (whole numbers) for Ogun, Ondo, Osun, Oyo | Children 12-23 months fully vaccinated with basic antigens |
| zero_dose_pct | PR157 Table 15 | Children 12-23 months with no vaccinations. Blank for Lagos, Ogun, Ondo, Osun, Oyo: these rows were not readable in the extract used. Refresh with `ingest/fetch_dhs.py`. |

State mortality rates are 10-year rates with wide confidence intervals in small states (for example Kwara 14, Ondo 15). Treat them as indicative and do not rank LGAs on mortality alone.
Values were transcribed from the published PDF. `ingest/fetch_dhs.py` re-pulls them from the official DHS API and the data-quality tests compare the two.
