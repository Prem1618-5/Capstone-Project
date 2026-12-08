# Stress test: does the fair band hold through a rate shock?

Both runs use the ablation settings (faster training); only the split dates differ.

| Split | Test sales | MdAPE | Within ±10% | 80% coverage | 90% coverage | 80% width |
|---|---:|---:|---:|---:|---:|---:|
| Normal split (test Aug 2025 - Jul 2026) | 130,792 | 9.3% | 52.8% | 78.3% | 88.9% | 36% |
| Rate-shock split (test Oct 2022 - Sep 2023) | 145,675 | 10.0% | 49.8% | 78.1% | 88.7% | 37% |

## 90% coverage by test month

| Month | Normal split (test Aug 2025 - Jul 2026) | Rate-shock split (test Oct 2022 - Sep 2023) |
|---|---:|---:|
| 2022-10 | n/a | 89.4% |
| 2022-11 | n/a | 89.4% |
| 2022-12 | n/a | 89.0% |
| 2023-01 | n/a | 89.1% |
| 2023-02 | n/a | 88.2% |
| 2023-03 | n/a | 87.8% |
| 2023-04 | n/a | 88.1% |
| 2023-05 | n/a | 88.4% |
| 2023-06 | n/a | 88.5% |
| 2023-07 | n/a | 88.5% |
| 2023-08 | n/a | 88.5% |
| 2023-09 | n/a | 88.7% |
| 2025-08 | 90.1% | n/a |
| 2025-09 | 90.1% | n/a |
| 2025-10 | 89.4% | n/a |
| 2025-11 | 89.0% | n/a |
| 2025-12 | 89.2% | n/a |
| 2026-01 | 88.6% | n/a |
| 2026-02 | 88.9% | n/a |
| 2026-03 | 87.8% | n/a |
| 2026-04 | 88.7% | n/a |
| 2026-05 | 88.2% | n/a |
| 2026-06 | 88.0% | n/a |
| 2026-07 | 87.9% | n/a |
