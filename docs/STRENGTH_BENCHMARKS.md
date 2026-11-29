# Strength comparisons

The small circled info control appears only for explicitly supported barbell squat, bench press and deadlift aliases. Machine, Smith, dumbbell, incline, cable and other variations do not inherit a benchmark. The optional overlay uses the existing Sunday typography, colors and backdrop-dismissal behavior. Its thin dial is the only additional visual. Nothing is added to unsupported charts.

## Source and reproducibility

Source: [OpenPowerlifting bulk download](https://openpowerlifting.gitlab.io/opl-csv/bulk-csv.html), snapshot `openpowerlifting-2026-11-14-6b8787a8.csv`.

The source competition data is public domain. The archive's license is retained in `data/openpowerlifting-LICENSE.txt`. Generated metadata includes the source URL, archive SHA-256, minimum sample size and accepted entry count. Only anonymous aggregate tables are bundled in `web/strength-benchmarks-data.js`; no names or raw meet records are shipped or sent to an external service.

Rebuild: `python3 scripts/build_strength_benchmarks.py /path/to/openpowerlifting-latest.zip`. Review generated coverage and tests before publishing a new snapshot.

Filters: full-power SBD meets; Raw equipment; Tested=Yes (a meet category, not proof of an individual drug test); recorded sex M/F; known age 18–99; bodyweight 30 to under 200 kg; positive total and all three positive best lifts; exclude DQ/DD/NS. Age groups: 18–39, 40–59 and 60+. Bodyweight groups: 10 kg, lower inclusive and upper exclusive.

Each name/sex contributes its best lift once per age/bodyweight group. OpenPowerlifting names include disambiguation where available; we do not attempt to resolve identities beyond the dataset. Values are interpolated sample quantiles at 5, 20, 50, 80 and 95 percent. Cells require at least 100 distinct names and strictly increasing thresholds. No interpolation or extrapolation across bodyweight/age groups. These are competitors, not representative gym-goers; raw includes sleeves but excludes wraps and supportive suits. Both squat styles and both deadlift stances may be present.

Sunday labels the five thresholds Beginner, Novice, Intermediate, Advanced and Elite. These are UI comparison bands, not a scientific classification of experience or a claim about the general population. Below the first threshold reads “Below reference range.” Above the last remains Elite. The needle interpolates *between thresholds* for visual position; it does not claim an exact percentile. Standard competition technique, self-selection and estimated-1RM uncertainty limit interpretation. Machine or variant performances must not be mapped to these numbers.

## Inputs and behavior

The overlay opens for the selected graph point, or the latest point when none is selected. It compares that day's best estimated 1RM, using the same 1–12-rep Epley calculation as the graph. No new estimate is created independently.

Bodyweight initially uses the latest weigh-in or body scan on/before that lift date. If missing, the user enters a comparison weight. Sex and age comparison groups are explicitly selected, never inferred from name or appearance. The group selections persist only in this browser, keyed to account ID. Comparison weight is temporary; health records do not change. The app-wide unit preference applies to all weights. Unknown or undersampled groups produce no rank. There is no height adjustment because the source does not record height.

The source, filtering, comparison population, tier interpretation and height limitation remain readable inside the overlay. Cached scripts and aggregated tables work offline. Backdrop/Escape/close dismissal returns focus to the trigger without activating the chart underneath.
