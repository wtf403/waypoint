# Health client contract

The standalone client defaults to disconnected and does not read, save, or share any health measurements. An explicit fictional example uses synthetic dates and labels; it is never a connected source or a claim about the user's data. Missing, pending and recorded zero values are distinct.

The future aggregate-only display contract requires an explicit requested metric subset, bounded seven-day period, valid timezone, typed units, source dates and consent for that selected information. Display only verified authorized aggregates; do not infer diagnoses, clinical advice, health scores or historical records. This client does not implement provider enrollment, account access or mutation. A future real source must independently verify authorized identity, read permissions, selected metrics/range and current consent before displaying data. Tests use only fictional examples and do not prove real account or mobile connectivity.
