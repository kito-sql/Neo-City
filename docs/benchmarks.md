# Neo-Sousse 2030 — Query Performance Benchmarks

> **Methodology:** Generated automatically by `scripts/benchmark_queries.py` using live `EXPLAIN (ANALYZE, BUFFERS)` (1 warmup + 1 measured run per variant). Time-series-heavy queries (`Q1`, `I1`, `I4`, `TS-GPS`) compare unindexed plain heap copies (`bench_baseline.*`, dropped after completion) against TimescaleDB hypertables + `ca_air_quality_hourly` continuous aggregate. Other queries compare `enable_indexscan/bitmapscan/indexonlyscan = off` against the deployed indexed schema.

## Environment & Dataset Scale

- **Captured at (UTC):** `2026-12-22T12:15:56.232329+00:00`
- **PostgreSQL:** `PostgreSQL 16.8 on x86_64-pc-linux-musl, compiled by gcc (Alpine 14.2.0) 14.2.0, 64-bit`
- **TimescaleDB:** `2.19.3`
- **`smartcity.sensor_reading` rows:** `277,707`
- **`smartcity.vehicle_position` rows:** `59,989`
- **Hypertable `smartcity.sensor_reading`:** `14` chunks
- **Hypertable `smartcity.vehicle_position`:** `91` chunks

## Summary Comparison Table

| Query | Description | Method | Baseline (ms) | Optimized (ms) | Speedup | Baseline Hits | Optimized Hits |
| --- | --- | --- | ---: | ---: | ---: | ---: | ---: |
| **Q1** | Polluted districts (last 24h) | `baseline_table` | 17.38 | 9.31 | **1.87x** | 91,388 | 147,004 |
| **Q2** | SLA sensor availability by district (30d) | `disable_indexes` | 0.55 | 0.45 | **1.22x** | 168 | 175 |
| **Q3** | Top eco-citizens ranking (pseudonymized) | `disable_indexes` | 2.43 | 2.55 | **0.95x** | 1,111 | 1,033 |
| **Q4** | Predictive interventions & savings (current month, Africa/Tunis) | `disable_indexes` | 0.28 | 0.18 | **1.54x** | 89 | 206 |
| **Q5** | Top autonomous trips by CO2 saved | `disable_indexes` | 26.12 | 25.90 | **1.01x** | 999 | 999 |
| **I1** | Traffic -> Pollution lag correlation (0-3h) | `baseline_table` | 60.66 | 153.32 | **0.40x** | 32,014 | 51,119 |
| **I2** | Maintenance MTBF, MTTR & ROI | `disable_indexes` | 0.92 | 1.34 | **0.69x** | 121 | 447 |
| **I3** | AI validation confusion matrix & calibration | `disable_indexes` | 0.27 | 0.27 | **1.00x** | 62 | 77 |
| **I4** | Sensor anomaly & frozen-sensor detection (rolling 7d Z-score) | `baseline_table` | 2213.75 | 2705.09 | **0.82x** | 14,404 | 48,151 |
| **I5** | Eco-mobility corridor prioritization | `disable_indexes` | >15000.00 (timeout) | 64.04 | **> 234.2x** | 0 | 2,459,658 |
| **I6** | Composite Neo-Sousse district sustainability index | `disable_indexes` | >15000.00 (timeout) | 79.26 | **> 189.3x** | 0 | 2,631,253 |
| **TS-GPS** | Vehicle telemetry slice (last 24h GPS pings) | `baseline_table` | 2.08 | 0.28 | **7.32x** | 1,410 | 342 |

## Detailed `EXPLAIN (ANALYZE, BUFFERS)` Plans

### Q1 — Polluted districts (last 24h)

- **Baseline:** `17.38 ms` (planning `0.67 ms`, shared hit `91,388`, read `0`)
- **Optimized:** `9.31 ms` (planning `3.42 ms`, shared hit `147,004`, read `0`)

<details><summary>Baseline EXPLAIN plan</summary>

```text
WindowAgg  (cost=7992.82..7993.24 rows=24 width=350) (actual time=15.848..17.240 rows=6 loops=1)
  Buffers: shared hit=9826
  ->  Sort  (cost=7992.82..7992.88 rows=24 width=342) (actual time=15.808..17.190 rows=6 loops=1)
        Sort Key: agg.avg_aqi DESC
        Sort Method: quicksort  Memory: 25kB
        Buffers: shared hit=9826
        ->  Subquery Scan on agg  (cost=7991.13..7992.27 rows=24 width=342) (actual time=15.294..17.179 rows=6 loops=1)
              Buffers: shared hit=9826
              ->  GroupAggregate  (cost=7991.13..7992.27 rows=24 width=342) (actual time=15.293..17.177 rows=6 loops=1)
                    Group Key: d.district_id
                    Buffers: shared hit=9826
                    ->  Sort  (cost=7991.13..7991.19 rows=24 width=408) (actual time=15.165..16.772 rows=3428 loops=1)
                          Sort Key: d.district_id
                          Sort Method: quicksort  Memory: 324kB
                          Buffers: shared hit=9826
                          ->  Nested Loop  (cost=1006.20..7990.58 rows=24 width=408) (actual time=11.752..15.834 rows=3428 loops=1)
                                Buffers: shared hit=9826
                                ->  Gather  (cost=1006.05..7988.15 rows=24 width=108) (actual time=11.742..15.138 rows=3428 loops=1)
                                      Workers Planned: 1
                                      Workers Launched: 1
                                      Buffers: shared hit=9814
                                      ->  Nested Loop  (cost=6.05..6985.75 rows=14 width=108) (actual time=9.263..11.484 rows=1714 loops=2)
                                            Buffers: shared hit=9814
                                            ->  Hash Join  (cost=5.90..6983.44 rows=14 width=12) (actual time=9.252..10.680 rows=1714 loops=2)
                                                  Hash Cond: (sr.sensor_id = s.sensor_id)
                                                  Buffers: shared hit=2957
                                                  ->  Parallel Seq Scan on sensor_reading_plain sr  (cost=0.00..6963.93 rows=3550 width=26) (actual time=9.078..10.293 rows=2832 loops=2)
                                                        Filter: (((data_quality)::text = ANY ('{valid,recalibrated}'::text[])) AND (ts <= now()) AND (ts >= (now() - '24:00:00'::interval)))
                                                        Rows Removed by Filter: 136022
                                                        Buffers: shared hit=2883
                                                  ->  Hash  (cost=5.89..5.89 rows=1 width=18) (actual time=0.067..0.068 rows=24 loops=2)
                                                        Buckets: 1024  Batches: 1  Memory Usage: 10kB
                                                        Buffers: shared hit=24
                                                        ->  Hash Join  (cost=2.38..5.89 rows=1 width=18) (actual time=0.050..0.063 rows=24 loops=2)
                                                              Hash Cond: (s.sensor_type_id = st.sensor_type_id)
                                                              Buffers: shared hit=24
                                                              ->  Seq Scan on sensor s  (cost=0.00..3.20 rows=120 width=20) (actual time=0.007..0.013 rows=120 loops=2)
                                                                    Buffers: shared hit=4
                                                              ->  Hash  (cost=2.36..2.36 rows=1 width=2) (actual time=0.014..0.015 rows=1 loops=2)
                                                                    Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                    Buffers: shared hit=5
                                                                    ->  Index Scan using sensor_type_code_key on sensor_type st  (cost=0.14..2.36 rows=1 width=2) (actual time=0.010..0.011 rows=1 loops=2)
                                                                          Index Cond: ((code)::text = 'air_quality'::text)
                                                                          Buffers: shared hit=5
                                            ->  Index Scan using metric_type_pkey on metric_type mt  (cost=0.14..0.16 rows=1 width=100) (actual time=0.000..0.000 rows=1 loops=3428)
                                                  Index Cond: (metric_type_id = sr.metric_type_id)
                                                  Buffers: shared hit=6857
                                ->  Memoize  (cost=0.15..0.28 rows=1 width=302) (actual time=0.000..0.000 rows=1 loops=3428)
                                      Cache Key: s.district_id
                                      Cache Mode: logical
                                      Hits: 3422  Misses: 6  Evictions: 0  Overflows: 0  Memory Usage: 1kB
                                      Buffers: shared hit=12
                                      ->  Index Scan using district_pkey on district d  (cost=0.14..0.27 rows=1 width=302) (actual time=0.001..0.001 rows=1 loops=6)
                                            Index Cond: (district_id = s.district_id)
                                            Buffers: shared hit=12
Planning:
  Buffers: shared hit=21
Planning Time: 0.667 ms
Execution Time: 17.375 ms
```
</details>

<details><summary>Optimized EXPLAIN plan</summary>

```text
Subquery Scan on "*SELECT*"  (cost=1763.10..1763.28 rows=14 width=347) (actual time=7.824..7.829 rows=6 loops=1)
  Buffers: shared hit=12063
  ->  Sort  (cost=1763.10..1763.14 rows=14 width=565) (actual time=7.823..7.827 rows=6 loops=1)
        Sort Key: (dense_rank() OVER (?)), agg.district_name
        Sort Method: quicksort  Memory: 25kB
        Buffers: shared hit=12063
        ->  WindowAgg  (cost=1762.59..1762.83 rows=14 width=565) (actual time=7.809..7.816 rows=6 loops=1)
              Buffers: shared hit=12063
              ->  Sort  (cost=1762.59..1762.62 rows=14 width=607) (actual time=7.805..7.809 rows=6 loops=1)
                    Sort Key: (COALESCE(agg.avg_aqi, agg.avg_pm25, '0'::numeric)) DESC
                    Sort Method: quicksort  Memory: 25kB
                    Buffers: shared hit=12063
                    ->  Subquery Scan on agg  (cost=1760.68..1762.32 rows=14 width=607) (actual time=7.214..7.796 rows=6 loops=1)
                          Buffers: shared hit=12063
                          ->  GroupAggregate  (cost=1760.68..1762.32 rows=14 width=575) (actual time=7.213..7.794 rows=6 loops=1)
                                Group Key: d.district_id
                                Buffers: shared hit=12063
                                ->  Sort  (cost=1760.68..1760.71 rows=14 width=429) (actual time=7.080..7.183 rows=3428 loops=1)
                                      Sort Key: d.district_id
                                      Sort Method: quicksort  Memory: 413kB
                                      Buffers: shared hit=12063
                                      ->  Nested Loop  (cost=6.51..1760.41 rows=14 width=429) (actual time=0.122..6.284 rows=3428 loops=1)
                                            Buffers: shared hit=12063
                                            ->  Nested Loop  (cost=6.36..1758.28 rows=14 width=128) (actual time=0.115..5.469 rows=3428 loops=1)
                                                  Buffers: shared hit=12051
                                                  ->  Hash Join  (cost=6.21..1755.81 rows=15 width=24) (actual time=0.109..3.853 rows=3428 loops=1)
                                                        Hash Cond: ("*SELECT* 1".sensor_id = s.sensor_id)
                                                        Buffers: shared hit=5195
                                                        ->  Append  (cost=0.31..1726.89 rows=6057 width=38) (actual time=0.066..3.219 rows=5664 loops=1)
                                                              Buffers: shared hit=5191
                                                              ->  Subquery Scan on "*SELECT* 1"  (cost=0.31..1655.60 rows=6043 width=38) (actual time=0.066..2.816 rows=5664 loops=1)
                                                                    Buffers: shared hit=5179
                                                                    ->  Result  (cost=0.31..1595.17 rows=6043 width=54) (actual time=0.066..2.512 rows=5664 loops=1)
                                                                          Buffers: shared hit=5179
                                                                          ->  Custom Scan (ChunkAppend) on _materialized_hypertable_10  (cost=0.31..1534.74 rows=6043 width=46) (actual time=0.065..2.177 rows=5664 loops=1)
                                                                                Chunks excluded during startup: 2
                                                                                Buffers: shared hit=5179
                                                                                ->  Index Scan using _hyper_10_115_chunk__materialized_hypertable_10_bucket_idx on _hyper_10_115_chunk  (cost=0.30..1529.82 rows=6041 width=46) (actual time=0.065..1.927 rows=5664 loops=1)
                                                                                      Index Cond: ((bucket < COALESCE(_timescaledb_functions.to_timestamp(_timescaledb_functions.cagg_watermark(10)), '-infinity'::timestamp with time zone)) AND (bucket >= (now() - '24:00:00'::interval)) AND (bucket <= now()))
                                                                                      Buffers: shared hit=5179
                                                              ->  Subquery Scan on "*SELECT* 2"  (cost=40.62..41.01 rows=14 width=38) (actual time=0.080..0.080 rows=0 loops=1)
                                                                    Buffers: shared hit=12
                                                                    ->  Finalize HashAggregate  (cost=40.62..40.87 rows=14 width=54) (actual time=0.080..0.080 rows=0 loops=1)
                                                                          Group Key: (time_bucket('01:00:00'::interval, sensor_reading.ts)), sensor_reading.sensor_id, sensor_reading.metric_type_id
                                                                          Batches: 1  Memory Usage: 24kB
                                                                          Buffers: shared hit=12
                                                                          ->  Custom Scan (ChunkAppend) on sensor_reading  (cost=0.29..37.68 rows=196 width=74) (actual time=0.079..0.079 rows=0 loops=1)
                                                                                Chunks excluded during startup: 13
                                                                                Buffers: shared hit=12
                                                                                ->  Partial HashAggregate  (cost=2.55..2.72 rows=14 width=74) (actual time=0.079..0.079 rows=0 loops=1)
                                                                                      Group Key: time_bucket('01:00:00'::interval, _hyper_6_21_chunk.ts), _hyper_6_21_chunk.sensor_id, _hyper_6_21_chunk.metric_type_id
                                                                                      Batches: 1  Memory Usage: 24kB
                                                                                      Buffers: shared hit=12
                                                                                      ->  Index Scan using _hyper_6_21_chunk_sensor_reading_ts_idx on _hyper_6_21_chunk  (cost=0.29..2.53 rows=1 width=34) (actual time=0.078..0.078 rows=0 loops=1)
                                                                                            Index Cond: (ts >= COALESCE(_timescaledb_functions.to_timestamp(_timescaledb_functions.cagg_watermark(10)), '-infinity'::timestamp with time zone))
                                                                                            Filter: (((data_quality)::text = ANY ('{valid,recalibrated}'::text[])) AND (time_bucket('01:00:00'::interval, ts) <= now()) AND (time_bucket('01:00:00'::interval, ts) >= (now() - '24:00:00'::interval)))
                                                                                            Buffers: shared hit=12
                                                        ->  Hash  (cost=5.89..5.89 rows=1 width=18) (actual time=0.039..0.040 rows=24 loops=1)
                                                              Buckets: 1024  Batches: 1  Memory Usage: 10kB
                                                              Buffers: shared hit=4
                                                              ->  Hash Join  (cost=2.38..5.89 rows=1 width=18) (actual time=0.023..0.035 rows=24 loops=1)
                                                                    Hash Cond: (s.sensor_type_id = st.sensor_type_id)
                                                                    Buffers: shared hit=4
                                                                    ->  Seq Scan on sensor s  (cost=0.00..3.20 rows=120 width=20) (actual time=0.004..0.008 rows=120 loops=1)
                                                                          Buffers: shared hit=2
                                                                    ->  Hash  (cost=2.36..2.36 rows=1 width=2) (actual time=0.009..0.009 rows=1 loops=1)
                                                                          Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                          Buffers: shared hit=2
                                                                          ->  Index Scan using sensor_type_code_key on sensor_type st  (cost=0.14..2.36 rows=1 width=2) (actual time=0.006..0.006 rows=1 loops=1)
                                                                                Index Cond: ((code)::text = 'air_quality'::text)
                                                                                Buffers: shared hit=2
                                                  ->  Index Scan using metric_type_pkey on metric_type mt  (cost=0.14..0.16 rows=1 width=108) (actual time=0.000..0.000 rows=1 loops=3428)
                                                        Index Cond: (metric_type_id = "*SELECT* 1".metric_type_id)
                                                        Buffers: shared hit=6856
                                            ->  Memoize  (cost=0.15..0.28 rows=1 width=303) (actual time=0.000..0.000 rows=1 loops=3428)
                                                  Cache Key: s.district_id
                                                  Cache Mode: logical
                                                  Hits: 3422  Misses: 6  Evictions: 0  Overflows: 0  Memory Usage: 1kB
                                                  Buffers: shared hit=12
                                                  ->  Index Scan using district_pkey on district d  (cost=0.14..0.27 rows=1 width=303) (actual time=0.001..0.001 rows=1 loops=6)
                                                        Index Cond: (district_id = s.district_id)
                                                        Buffers: shared hit=12
Planning:
  Buffers: shared hit=393
Planning Time: 3.418 ms
Execution Time: 9.307 ms
```
</details>

### Q2 — SLA sensor availability by district (30d)

- **Baseline:** `0.55 ms` (planning `0.71 ms`, shared hit `168`, read `0`)
- **Optimized:** `0.45 ms` (planning `0.65 ms`, shared hit `175`, read `0`)

<details><summary>Baseline EXPLAIN plan</summary>

```text
Subquery Scan on "*SELECT*"  (cost=1802.79..1803.29 rows=200 width=267) (actual time=0.435..0.438 rows=6 loops=1)
  Buffers: shared hit=19
  ->  Sort  (cost=1802.79..1803.29 rows=200 width=453) (actual time=0.434..0.436 rows=6 loops=1)
        Sort Key: (round(((100.0 * COALESCE(du.active_hours, '0'::numeric)) / NULLIF(du.total_hours, '0'::numeric)), 2)) DESC NULLS LAST, d.name
        Sort Method: quicksort  Memory: 25kB
        Buffers: shared hit=19
        ->  Hash Left Join  (cost=40.54..1795.15 rows=200 width=453) (actual time=0.393..0.425 rows=6 loops=1)
              Hash Cond: (d.district_id = du.district_id)
              Buffers: shared hit=19
              ->  Nested Loop Left Join  (cost=8.72..1755.79 rows=200 width=311) (actual time=0.081..0.103 rows=6 loops=1)
                    Join Filter: (sn.district_id = d.district_id)
                    Rows Removed by Join Filter: 15
                    Buffers: shared hit=10
                    ->  Seq Scan on district d  (cost=0.00..12.00 rows=200 width=303) (actual time=0.002..0.003 rows=6 loops=1)
                          Buffers: shared hit=1
                    ->  Materialize  (cost=8.72..1725.87 rows=6 width=10) (actual time=0.013..0.016 rows=4 loops=6)
                          Buffers: shared hit=9
                          ->  Subquery Scan on sn  (cost=8.72..1725.84 rows=6 width=10) (actual time=0.074..0.091 rows=6 loops=1)
                                Buffers: shared hit=9
                                ->  GroupAggregate  (cost=8.72..1725.78 rows=6 width=10) (actual time=0.074..0.090 rows=6 loops=1)
                                      Group Key: s.district_id
                                      Buffers: shared hit=9
                                      ->  Sort  (cost=8.72..9.01 rows=117 width=18) (actual time=0.025..0.029 rows=120 loops=1)
                                            Sort Key: s.district_id
                                            Sort Method: quicksort  Memory: 30kB
                                            Buffers: shared hit=2
                                            ->  Seq Scan on sensor s  (cost=0.00..4.70 rows=117 width=18) (actual time=0.003..0.012 rows=120 loops=1)
                                                  Filter: ((installed_at <= now()) AND ((retired_at IS NULL) OR (retired_at > (now() - '30 days'::interval))))
                                                  Buffers: shared hit=2
                                      SubPlan 2
                                        ->  Seq Scan on sensor_status_history sh  (cost=0.00..13.39 rows=70 width=16) (actual time=0.002..0.026 rows=109 loops=1)
                                              Filter: ((ended_at IS NULL) AND ((status)::text = 'active'::text))
                                              Rows Removed by Filter: 402
                                              Buffers: shared hit=7
              ->  Hash  (cost=31.74..31.74 rows=6 width=130) (actual time=0.302..0.302 rows=6 loops=1)
                    Buckets: 1024  Batches: 1  Memory Usage: 9kB
                    Buffers: shared hit=9
                    ->  Subquery Scan on du  (cost=31.56..31.74 rows=6 width=130) (actual time=0.292..0.295 rows=6 loops=1)
                          Buffers: shared hit=9
                          ->  HashAggregate  (cost=31.56..31.68 rows=6 width=130) (actual time=0.291..0.295 rows=6 loops=1)
                                Group Key: s_1.district_id
                                Batches: 1  Memory Usage: 24kB
                                Buffers: shared hit=9
                                ->  Hash Join  (cost=5.20..24.15 rows=57 width=43) (actual time=0.040..0.192 rows=123 loops=1)
                                      Hash Cond: (h.sensor_id = s_1.sensor_id)
                                      Buffers: shared hit=9
                                      ->  Seq Scan on sensor_status_history h  (cost=0.00..18.50 rows=170 width=41) (actual time=0.003..0.139 rows=123 loops=1)
                                            Filter: ((started_at < now()) AND (COALESCE(ended_at, 'infinity'::timestamp with time zone) > (now() - '30 days'::interval)))
                                            Rows Removed by Filter: 388
                                            Buffers: shared hit=7
                                      ->  Hash  (cost=4.70..4.70 rows=40 width=34) (actual time=0.033..0.034 rows=120 loops=1)
                                            Buckets: 1024  Batches: 1  Memory Usage: 16kB
                                            Buffers: shared hit=2
                                            ->  Seq Scan on sensor s_1  (cost=0.00..4.70 rows=40 width=34) (actual time=0.001..0.017 rows=120 loops=1)
                                                  Filter: ((installed_at < now()) AND (COALESCE(retired_at, 'infinity'::timestamp with time zone) > (now() - '30 days'::interval)))
                                                  Buffers: shared hit=2
Planning:
  Buffers: shared hit=15
Planning Time: 0.713 ms
Execution Time: 0.554 ms
```
</details>

<details><summary>Optimized EXPLAIN plan</summary>

```text
Subquery Scan on "*SELECT*"  (cost=341.75..342.25 rows=200 width=267) (actual time=0.331..0.333 rows=6 loops=1)
  Buffers: shared hit=20
  ->  Sort  (cost=341.75..342.25 rows=200 width=453) (actual time=0.330..0.332 rows=6 loops=1)
        Sort Key: (round(((100.0 * COALESCE(du.active_hours, '0'::numeric)) / NULLIF(du.total_hours, '0'::numeric)), 2)) DESC NULLS LAST, d.name
        Sort Method: quicksort  Memory: 25kB
        Buffers: shared hit=20
        ->  Hash Left Join  (cost=314.03..334.11 rows=200 width=453) (actual time=0.312..0.322 rows=6 loops=1)
              Hash Cond: (d.district_id = du.district_id)
              Buffers: shared hit=20
              ->  Hash Left Join  (cost=282.22..294.75 rows=200 width=311) (actual time=0.079..0.081 rows=6 loops=1)
                    Hash Cond: (d.district_id = sn.district_id)
                    Buffers: shared hit=11
                    ->  Seq Scan on district d  (cost=0.00..12.00 rows=200 width=303) (actual time=0.002..0.002 rows=6 loops=1)
                          Buffers: shared hit=1
                    ->  Hash  (cost=282.14..282.14 rows=6 width=10) (actual time=0.070..0.070 rows=6 loops=1)
                          Buckets: 1024  Batches: 1  Memory Usage: 9kB
                          Buffers: shared hit=10
                          ->  Subquery Scan on sn  (cost=281.99..282.14 rows=6 width=10) (actual time=0.065..0.067 rows=6 loops=1)
                                Buffers: shared hit=10
                                ->  HashAggregate  (cost=281.99..282.08 rows=6 width=10) (actual time=0.065..0.066 rows=6 loops=1)
                                      Group Key: s.district_id
                                      Batches: 1  Memory Usage: 24kB
                                      Buffers: shared hit=10
                                      ->  Seq Scan on sensor s  (cost=0.00..4.70 rows=117 width=18) (actual time=0.002..0.011 rows=120 loops=1)
                                            Filter: ((installed_at <= now()) AND ((retired_at IS NULL) OR (retired_at > (now() - '30 days'::interval))))
                                            Buffers: shared hit=2
                                      SubPlan 2
                                        ->  Bitmap Heap Scan on sensor_status_history sh  (cost=2.95..11.41 rows=70 width=16) (actual time=0.009..0.021 rows=109 loops=1)
                                              Recheck Cond: (ended_at IS NULL)
                                              Filter: ((status)::text = 'active'::text)
                                              Rows Removed by Filter: 8
                                              Heap Blocks: exact=7
                                              Buffers: shared hit=8
                                              ->  Bitmap Index Scan on uq_sensor_status_open  (cost=0.00..2.93 rows=117 width=0) (actual time=0.003..0.003 rows=117 loops=1)
                                                    Buffers: shared hit=1
              ->  Hash  (cost=31.74..31.74 rows=6 width=130) (actual time=0.223..0.224 rows=6 loops=1)
                    Buckets: 1024  Batches: 1  Memory Usage: 9kB
                    Buffers: shared hit=9
                    ->  Subquery Scan on du  (cost=31.56..31.74 rows=6 width=130) (actual time=0.214..0.218 rows=6 loops=1)
                          Buffers: shared hit=9
                          ->  HashAggregate  (cost=31.56..31.68 rows=6 width=130) (actual time=0.214..0.217 rows=6 loops=1)
                                Group Key: s_1.district_id
                                Batches: 1  Memory Usage: 24kB
                                Buffers: shared hit=9
                                ->  Hash Join  (cost=5.20..24.15 rows=57 width=43) (actual time=0.039..0.108 rows=123 loops=1)
                                      Hash Cond: (h.sensor_id = s_1.sensor_id)
                                      Buffers: shared hit=9
                                      ->  Seq Scan on sensor_status_history h  (cost=0.00..18.50 rows=170 width=41) (actual time=0.002..0.057 rows=123 loops=1)
                                            Filter: ((started_at < now()) AND (COALESCE(ended_at, 'infinity'::timestamp with time zone) > (now() - '30 days'::interval)))
                                            Rows Removed by Filter: 388
                                            Buffers: shared hit=7
                                      ->  Hash  (cost=4.70..4.70 rows=40 width=34) (actual time=0.033..0.033 rows=120 loops=1)
                                            Buckets: 1024  Batches: 1  Memory Usage: 16kB
                                            Buffers: shared hit=2
                                            ->  Seq Scan on sensor s_1  (cost=0.00..4.70 rows=40 width=34) (actual time=0.001..0.017 rows=120 loops=1)
                                                  Filter: ((installed_at < now()) AND (COALESCE(retired_at, 'infinity'::timestamp with time zone) > (now() - '30 days'::interval)))
                                                  Buffers: shared hit=2
Planning:
  Buffers: shared hit=15
Planning Time: 0.653 ms
Execution Time: 0.453 ms
```
</details>

### Q3 — Top eco-citizens ranking (pseudonymized)

- **Baseline:** `2.43 ms` (planning `0.63 ms`, shared hit `1,111`, read `0`)
- **Optimized:** `2.55 ms` (planning `0.59 ms`, shared hit `1,033`, read `0`)

<details><summary>Baseline EXPLAIN plan</summary>

```text
Limit  (cost=335.17..335.23 rows=25 width=400) (actual time=2.247..2.252 rows=25 loops=1)
  Buffers: shared hit=82
  ->  Sort  (cost=335.17..335.99 rows=327 width=400) (actual time=2.247..2.250 rows=25 loops=1)
        Sort Key: (dense_rank() OVER (?)), v_citizen_engagement_score.analytic_pseudonym
        Sort Method: top-N heapsort  Memory: 28kB
        Buffers: shared hit=82
        ->  WindowAgg  (cost=314.97..321.51 rows=327 width=400) (actual time=2.094..2.190 rows=327 loops=1)
              Buffers: shared hit=82
              ->  Sort  (cost=314.97..315.79 rows=327 width=392) (actual time=2.093..2.105 rows=327 loops=1)
                    Sort Key: v_citizen_engagement_score.total_co2_saved_kg DESC, v_citizen_engagement_score.total_engagement_score DESC
                    Sort Method: quicksort  Memory: 60kB
                    Buffers: shared hit=82
                    ->  Subquery Scan on v_citizen_engagement_score  (cost=289.87..301.32 rows=327 width=392) (actual time=1.720..1.986 rows=327 loops=1)
                          Buffers: shared hit=82
                          ->  WindowAgg  (cost=289.87..301.32 rows=327 width=392) (actual time=1.719..1.968 rows=327 loops=1)
                                Buffers: shared hit=82
                                ->  Sort  (cost=289.87..290.69 rows=327 width=360) (actual time=1.681..1.692 rows=327 loops=1)
                                      Sort Key: (((COALESCE(ca.consultation_points, 0) + COALESCE(((COALESCE(sum(ea.awarded_points), '0'::bigint))::integer), 0)) + (COALESCE(pa.low_carbon_pref_count, 0) * 5)))
                                      Sort Method: quicksort  Memory: 58kB
                                      Buffers: shared hit=82
                                      ->  Hash Left Join  (cost=258.37..276.21 rows=327 width=360) (actual time=1.367..1.580 rows=327 loops=1)
                                            Hash Cond: (c.citizen_id = pa.citizen_id)
                                            Buffers: shared hit=82
                                            ->  Hash Left Join  (cost=199.80..214.32 rows=327 width=368) (actual time=0.994..1.169 rows=327 loops=1)
                                                  Hash Cond: (c.citizen_id = ca.citizen_id)
                                                  Buffers: shared hit=73
                                                  ->  Hash Join  (cost=116.59..130.24 rows=327 width=360) (actual time=0.561..0.706 rows=327 loops=1)
                                                        Hash Cond: (c.district_id = d.district_id)
                                                        Buffers: shared hit=45
                                                        ->  Hash Right Join  (cost=102.09..114.86 rows=327 width=60) (actual time=0.548..0.664 rows=327 loops=1)
                                                              Hash Cond: (ea.citizen_id = c.citizen_id)
                                                              Buffers: shared hit=44
                                                              ->  HashAggregate  (cost=85.00..92.82 rows=391 width=40) (actual time=0.465..0.540 rows=391 loops=1)
                                                                    Group Key: ea.citizen_id
                                                                    Batches: 1  Memory Usage: 285kB
                                                                    Buffers: shared hit=35
                                                                    ->  Seq Scan on citizen_eco_action ea  (cost=0.00..60.00 rows=2500 width=26) (actual time=0.001..0.090 rows=2500 loops=1)
                                                                          Buffers: shared hit=35
                                                              ->  Hash  (cost=13.00..13.00 rows=327 width=36) (actual time=0.077..0.077 rows=327 loops=1)
                                                                    Buckets: 1024  Batches: 1  Memory Usage: 30kB
                                                                    Buffers: shared hit=9
                                                                    ->  Seq Scan on citizen c  (cost=0.00..13.00 rows=327 width=36) (actual time=0.002..0.034 rows=327 loops=1)
                                                                          Filter: data_consent
                                                                          Rows Removed by Filter: 73
                                                                          Buffers: shared hit=9
                                                        ->  Hash  (cost=12.00..12.00 rows=200 width=302) (actual time=0.009..0.009 rows=6 loops=1)
                                                              Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                              Buffers: shared hit=1
                                                              ->  Seq Scan on district d  (cost=0.00..12.00 rows=200 width=302) (actual time=0.003..0.004 rows=6 loops=1)
                                                                    Buffers: shared hit=1
                                                  ->  Hash  (cost=78.29..78.29 rows=394 width=24) (actual time=0.427..0.427 rows=394 loops=1)
                                                        Buckets: 1024  Batches: 1  Memory Usage: 30kB
                                                        Buffers: shared hit=28
                                                        ->  Subquery Scan on ca  (cost=68.44..78.29 rows=394 width=24) (actual time=0.346..0.388 rows=394 loops=1)
                                                              Buffers: shared hit=28
                                                              ->  HashAggregate  (cost=68.44..74.35 rows=394 width=24) (actual time=0.346..0.369 rows=394 loops=1)
                                                                    Group Key: cp.citizen_id
                                                                    Batches: 1  Memory Usage: 61kB
                                                                    Buffers: shared hit=28
                                                                    ->  Hash Join  (cost=13.15..57.94 rows=1400 width=20) (actual time=0.014..0.194 rows=1400 loops=1)
                                                                          Hash Cond: (cp.consultation_id = co.consultation_id)
                                                                          Buffers: shared hit=28
                                                                          ->  Seq Scan on consultation_participation cp  (cost=0.00..41.00 rows=1400 width=32) (actual time=0.001..0.052 rows=1400 loops=1)
                                                                                Buffers: shared hit=27
                                                                          ->  Hash  (cost=11.40..11.40 rows=140 width=20) (actual time=0.006..0.006 rows=12 loops=1)
                                                                                Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                Buffers: shared hit=1
                                                                                ->  Seq Scan on consultation co  (cost=0.00..11.40 rows=140 width=20) (actual time=0.001..0.002 rows=12 loops=1)
                                                                                      Buffers: shared hit=1
                                            ->  Hash  (cost=53.57..53.57 rows=400 width=20) (actual time=0.369..0.369 rows=400 loops=1)
                                                  Buckets: 1024  Batches: 1  Memory Usage: 29kB
                                                  Buffers: shared hit=9
                                                  ->  Subquery Scan on pa  (cost=44.57..53.57 rows=400 width=20) (actual time=0.282..0.322 rows=400 loops=1)
                                                        Buffers: shared hit=9
                                                        ->  HashAggregate  (cost=44.57..49.57 rows=400 width=20) (actual time=0.282..0.303 rows=400 loops=1)
                                                              Group Key: cmp.citizen_id
                                                              Batches: 1  Memory Usage: 61kB
                                                              Buffers: shared hit=9
                                                              ->  Hash Join  (cost=15.18..38.52 rows=1211 width=17) (actual time=0.013..0.159 rows=1211 loops=1)
                                                                    Hash Cond: (cmp.mobility_type_id = mt.mobility_type_id)
                                                                    Buffers: shared hit=9
                                                                    ->  Seq Scan on citizen_mobility_preference cmp  (cost=0.00..20.11 rows=1211 width=18) (actual time=0.001..0.044 rows=1211 loops=1)
                                                                          Buffers: shared hit=8
                                                                    ->  Hash  (cost=12.30..12.30 rows=230 width=3) (actual time=0.005..0.005 rows=8 loops=1)
                                                                          Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                          Buffers: shared hit=1
                                                                          ->  Seq Scan on mobility_type mt  (cost=0.00..12.30 rows=230 width=3) (actual time=0.001..0.002 rows=8 loops=1)
                                                                                Buffers: shared hit=1
Planning:
  Buffers: shared hit=16
Planning Time: 0.631 ms
Execution Time: 2.429 ms
```
</details>

<details><summary>Optimized EXPLAIN plan</summary>

```text
Limit  (cost=322.82..322.88 rows=25 width=400) (actual time=2.358..2.362 rows=25 loops=1)
  Buffers: shared hit=78
  ->  Sort  (cost=322.82..323.64 rows=327 width=400) (actual time=2.357..2.361 rows=25 loops=1)
        Sort Key: (dense_rank() OVER (?)), v_citizen_engagement_score.analytic_pseudonym
        Sort Method: top-N heapsort  Memory: 28kB
        Buffers: shared hit=78
        ->  WindowAgg  (cost=302.62..309.16 rows=327 width=400) (actual time=2.212..2.301 rows=327 loops=1)
              Buffers: shared hit=78
              ->  Sort  (cost=302.62..303.44 rows=327 width=392) (actual time=2.211..2.222 rows=327 loops=1)
                    Sort Key: v_citizen_engagement_score.total_co2_saved_kg DESC, v_citizen_engagement_score.total_engagement_score DESC
                    Sort Method: quicksort  Memory: 60kB
                    Buffers: shared hit=78
                    ->  Subquery Scan on v_citizen_engagement_score  (cost=277.52..288.97 rows=327 width=392) (actual time=1.826..2.107 rows=327 loops=1)
                          Buffers: shared hit=78
                          ->  WindowAgg  (cost=277.52..288.97 rows=327 width=392) (actual time=1.825..2.087 rows=327 loops=1)
                                Buffers: shared hit=78
                                ->  Sort  (cost=277.52..278.34 rows=327 width=360) (actual time=1.783..1.795 rows=327 loops=1)
                                      Sort Key: (((COALESCE(ca.consultation_points, 0) + COALESCE(((COALESCE(sum(ea.awarded_points), '0'::bigint))::integer), 0)) + (COALESCE(pa.low_carbon_pref_count, 0) * 5)))
                                      Sort Method: quicksort  Memory: 58kB
                                      Buffers: shared hit=78
                                      ->  Hash Left Join  (cost=237.51..263.86 rows=327 width=360) (actual time=1.396..1.696 rows=327 loops=1)
                                            Hash Cond: (c.citizen_id = pa.citizen_id)
                                            Buffers: shared hit=78
                                            ->  Hash Left Join  (cost=178.93..201.97 rows=327 width=368) (actual time=1.027..1.286 rows=327 loops=1)
                                                  Hash Cond: (c.citizen_id = ca.citizen_id)
                                                  Buffers: shared hit=69
                                                  ->  Nested Loop  (cost=102.24..124.41 rows=327 width=360) (actual time=0.558..0.750 rows=327 loops=1)
                                                        Buffers: shared hit=56
                                                        ->  Hash Right Join  (cost=102.09..114.86 rows=327 width=60) (actual time=0.545..0.667 rows=327 loops=1)
                                                              Hash Cond: (ea.citizen_id = c.citizen_id)
                                                              Buffers: shared hit=44
                                                              ->  HashAggregate  (cost=85.00..92.82 rows=391 width=40) (actual time=0.469..0.552 rows=391 loops=1)
                                                                    Group Key: ea.citizen_id
                                                                    Batches: 1  Memory Usage: 285kB
                                                                    Buffers: shared hit=35
                                                                    ->  Seq Scan on citizen_eco_action ea  (cost=0.00..60.00 rows=2500 width=26) (actual time=0.001..0.089 rows=2500 loops=1)
                                                                          Buffers: shared hit=35
                                                              ->  Hash  (cost=13.00..13.00 rows=327 width=36) (actual time=0.073..0.073 rows=327 loops=1)
                                                                    Buckets: 1024  Batches: 1  Memory Usage: 30kB
                                                                    Buffers: shared hit=9
                                                                    ->  Seq Scan on citizen c  (cost=0.00..13.00 rows=327 width=36) (actual time=0.003..0.031 rows=327 loops=1)
                                                                          Filter: data_consent
                                                                          Rows Removed by Filter: 73
                                                                          Buffers: shared hit=9
                                                        ->  Memoize  (cost=0.15..0.21 rows=1 width=302) (actual time=0.000..0.000 rows=1 loops=327)
                                                              Cache Key: c.district_id
                                                              Cache Mode: logical
                                                              Hits: 321  Misses: 6  Evictions: 0  Overflows: 0  Memory Usage: 1kB
                                                              Buffers: shared hit=12
                                                              ->  Index Scan using district_pkey on district d  (cost=0.14..0.20 rows=1 width=302) (actual time=0.002..0.002 rows=1 loops=6)
                                                                    Index Cond: (district_id = c.district_id)
                                                                    Buffers: shared hit=12
                                                  ->  Hash  (cost=71.76..71.76 rows=394 width=24) (actual time=0.462..0.463 rows=394 loops=1)
                                                        Buckets: 1024  Batches: 1  Memory Usage: 30kB
                                                        Buffers: shared hit=13
                                                        ->  Subquery Scan on ca  (cost=61.91..71.76 rows=394 width=24) (actual time=0.359..0.421 rows=394 loops=1)
                                                              Buffers: shared hit=13
                                                              ->  HashAggregate  (cost=61.91..67.82 rows=394 width=24) (actual time=0.358..0.402 rows=394 loops=1)
                                                                    Group Key: cp.citizen_id
                                                                    Batches: 1  Memory Usage: 61kB
                                                                    Buffers: shared hit=13
                                                                    ->  Hash Join  (cost=13.43..51.41 rows=1400 width=20) (actual time=0.023..0.216 rows=1400 loops=1)
                                                                          Hash Cond: (cp.consultation_id = co.consultation_id)
                                                                          Buffers: shared hit=13
                                                                          ->  Index Only Scan using consultation_participation_citizen_id_consultation_id_key on consultation_participation cp  (cost=0.28..34.48 rows=1400 width=32) (actual time=0.009..0.085 rows=1400 loops=1)
                                                                                Heap Fetches: 0
                                                                                Buffers: shared hit=12
                                                                          ->  Hash  (cost=11.40..11.40 rows=140 width=20) (actual time=0.007..0.008 rows=12 loops=1)
                                                                                Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                Buffers: shared hit=1
                                                                                ->  Seq Scan on consultation co  (cost=0.00..11.40 rows=140 width=20) (actual time=0.001..0.002 rows=12 loops=1)
                                                                                      Buffers: shared hit=1
                                            ->  Hash  (cost=53.57..53.57 rows=400 width=20) (actual time=0.364..0.365 rows=400 loops=1)
                                                  Buckets: 1024  Batches: 1  Memory Usage: 29kB
                                                  Buffers: shared hit=9
                                                  ->  Subquery Scan on pa  (cost=44.57..53.57 rows=400 width=20) (actual time=0.278..0.317 rows=400 loops=1)
                                                        Buffers: shared hit=9
                                                        ->  HashAggregate  (cost=44.57..49.57 rows=400 width=20) (actual time=0.278..0.299 rows=400 loops=1)
                                                              Group Key: cmp.citizen_id
                                                              Batches: 1  Memory Usage: 61kB
                                                              Buffers: shared hit=9
                                                              ->  Hash Join  (cost=15.18..38.52 rows=1211 width=17) (actual time=0.011..0.158 rows=1211 loops=1)
                                                                    Hash Cond: (cmp.mobility_type_id = mt.mobility_type_id)
                                                                    Buffers: shared hit=9
                                                                    ->  Seq Scan on citizen_mobility_preference cmp  (cost=0.00..20.11 rows=1211 width=18) (actual time=0.001..0.041 rows=1211 loops=1)
                                                                          Buffers: shared hit=8
                                                                    ->  Hash  (cost=12.30..12.30 rows=230 width=3) (actual time=0.005..0.005 rows=8 loops=1)
                                                                          Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                          Buffers: shared hit=1
                                                                          ->  Seq Scan on mobility_type mt  (cost=0.00..12.30 rows=230 width=3) (actual time=0.001..0.002 rows=8 loops=1)
                                                                                Buffers: shared hit=1
Planning:
  Buffers: shared hit=16
Planning Time: 0.595 ms
Execution Time: 2.550 ms
```
</details>

### Q4 — Predictive interventions & savings (current month, Africa/Tunis)

- **Baseline:** `0.28 ms` (planning `0.80 ms`, shared hit `89`, read `0`)
- **Optimized:** `0.18 ms` (planning `0.74 ms`, shared hit `206`, read `0`)

<details><summary>Baseline EXPLAIN plan</summary>

```text
GroupAggregate  (cost=44.89..59.93 rows=1 width=256) (actual time=0.189..0.192 rows=1 loops=1)
  Buffers: shared hit=9
  ->  Nested Loop Left Join  (cost=44.89..59.53 rows=15 width=134) (actual time=0.170..0.180 rows=16 loops=1)
        Buffers: shared hit=9
        ->  Result  (cost=0.00..0.01 rows=1 width=0) (actual time=0.000..0.000 rows=1 loops=1)
        ->  Hash Join  (cost=44.89..59.22 rows=15 width=1250) (actual time=0.169..0.178 rows=16 loops=1)
              Hash Cond: (i.cost_ref_id = cr.cost_ref_id)
              Buffers: shared hit=9
              ->  Hash Join  (cost=30.16..44.38 rows=15 width=42) (actual time=0.158..0.162 rows=16 loops=1)
                    Hash Cond: (st.sensor_type_id = s.sensor_type_id)
                    Buffers: shared hit=8
                    ->  Seq Scan on sensor_type st  (cost=0.00..12.50 rows=250 width=2) (actual time=0.001..0.001 rows=5 loops=1)
                          Buffers: shared hit=1
                    ->  Hash  (cost=29.98..29.98 rows=15 width=44) (actual time=0.152..0.154 rows=16 loops=1)
                          Buckets: 1024  Batches: 1  Memory Usage: 10kB
                          Buffers: shared hit=7
                          ->  Hash Join  (cost=16.58..29.98 rows=15 width=44) (actual time=0.145..0.148 rows=16 loops=1)
                                Hash Cond: (d.district_id = s.district_id)
                                Buffers: shared hit=7
                                ->  Seq Scan on district d  (cost=0.00..12.00 rows=200 width=2) (actual time=0.001..0.001 rows=6 loops=1)
                                      Buffers: shared hit=1
                                ->  Hash  (cost=16.39..16.39 rows=15 width=46) (actual time=0.139..0.139 rows=16 loops=1)
                                      Buckets: 1024  Batches: 1  Memory Usage: 10kB
                                      Buffers: shared hit=6
                                      ->  Hash Join  (cost=4.70..16.39 rows=15 width=46) (actual time=0.028..0.135 rows=16 loops=1)
                                            Hash Cond: (i.sensor_id = s.sensor_id)
                                            Buffers: shared hit=6
                                            ->  Seq Scan on intervention i  (cost=0.00..11.65 rows=15 width=58) (actual time=0.005..0.108 rows=16 loops=1)
                                                  Filter: (((status)::text <> 'cancelled'::text) AND ((nature)::text = 'predictive'::text) AND (started_at >= (date_trunc('month'::text, (now() AT TIME ZONE 'Africa/Tunis'::text)) AT TIME ZONE 'Africa/Tunis'::text)) AND (started_at < ((date_trunc('month'::text, (now() AT TIME ZONE 'Africa/Tunis'::text)) + '1 mon'::interval) AT TIME ZONE 'Africa/Tunis'::text)))
                                                  Rows Removed by Filter: 164
                                                  Buffers: shared hit=4
                                            ->  Hash  (cost=3.20..3.20 rows=120 width=20) (actual time=0.019..0.020 rows=120 loops=1)
                                                  Buckets: 1024  Batches: 1  Memory Usage: 15kB
                                                  Buffers: shared hit=2
                                                  ->  Seq Scan on sensor s  (cost=0.00..3.20 rows=120 width=20) (actual time=0.001..0.007 rows=120 loops=1)
                                                        Buffers: shared hit=2
              ->  Hash  (cost=12.10..12.10 rows=210 width=36) (actual time=0.007..0.007 rows=10 loops=1)
                    Buckets: 1024  Batches: 1  Memory Usage: 9kB
                    Buffers: shared hit=1
                    ->  Seq Scan on maintenance_cost_ref cr  (cost=0.00..12.10 rows=210 width=36) (actual time=0.003..0.004 rows=10 loops=1)
                          Buffers: shared hit=1
Planning:
  Buffers: shared hit=16
Planning Time: 0.795 ms
Execution Time: 0.276 ms
```
</details>

<details><summary>Optimized EXPLAIN plan</summary>

```text
GroupAggregate  (cost=5.33..20.66 rows=1 width=256) (actual time=0.095..0.096 rows=1 loops=1)
  Buffers: shared hit=30
  ->  Nested Loop Left Join  (cost=5.33..20.26 rows=15 width=134) (actual time=0.057..0.086 rows=16 loops=1)
        Buffers: shared hit=30
        ->  Result  (cost=0.00..0.01 rows=1 width=0) (actual time=0.000..0.000 rows=1 loops=1)
        ->  Nested Loop  (cost=5.33..19.95 rows=15 width=1250) (actual time=0.053..0.081 rows=16 loops=1)
              Buffers: shared hit=30
              ->  Nested Loop  (cost=5.17..17.70 rows=15 width=72) (actual time=0.046..0.063 rows=16 loops=1)
                    Buffers: shared hit=20
                    ->  Hash Join  (cost=5.02..15.79 rows=15 width=74) (actual time=0.038..0.050 rows=16 loops=1)
                          Hash Cond: (i.sensor_id = s.sensor_id)
                          Buffers: shared hit=12
                          ->  Nested Loop  (cost=0.32..11.05 rows=15 width=86) (actual time=0.012..0.022 rows=16 loops=1)
                                Buffers: shared hit=10
                                ->  Index Scan using idx_intervention_predictive_started on intervention i  (cost=0.17..5.19 rows=15 width=58) (actual time=0.006..0.009 rows=16 loops=1)
                                      Index Cond: ((started_at >= (date_trunc('month'::text, (now() AT TIME ZONE 'Africa/Tunis'::text)) AT TIME ZONE 'Africa/Tunis'::text)) AND (started_at < ((date_trunc('month'::text, (now() AT TIME ZONE 'Africa/Tunis'::text)) + '1 mon'::interval) AT TIME ZONE 'Africa/Tunis'::text)))
                                      Filter: ((status)::text <> 'cancelled'::text)
                                      Rows Removed by Filter: 1
                                      Buffers: shared hit=2
                                ->  Memoize  (cost=0.15..0.98 rows=1 width=36) (actual time=0.001..0.001 rows=1 loops=16)
                                      Cache Key: i.cost_ref_id
                                      Cache Mode: logical
                                      Hits: 12  Misses: 4  Evictions: 0  Overflows: 0  Memory Usage: 1kB
                                      Buffers: shared hit=8
                                      ->  Index Scan using maintenance_cost_ref_pkey on maintenance_cost_ref cr  (cost=0.14..0.97 rows=1 width=36) (actual time=0.001..0.001 rows=1 loops=4)
                                            Index Cond: (cost_ref_id = i.cost_ref_id)
                                            Buffers: shared hit=8
                          ->  Hash  (cost=3.20..3.20 rows=120 width=20) (actual time=0.024..0.024 rows=120 loops=1)
                                Buckets: 1024  Batches: 1  Memory Usage: 15kB
                                Buffers: shared hit=2
                                ->  Seq Scan on sensor s  (cost=0.00..3.20 rows=120 width=20) (actual time=0.002..0.008 rows=120 loops=1)
                                      Buffers: shared hit=2
                    ->  Memoize  (cost=0.15..0.28 rows=1 width=2) (actual time=0.001..0.001 rows=1 loops=16)
                          Cache Key: s.sensor_type_id
                          Cache Mode: logical
                          Hits: 12  Misses: 4  Evictions: 0  Overflows: 0  Memory Usage: 1kB
                          Buffers: shared hit=8
                          ->  Index Only Scan using sensor_type_pkey on sensor_type st  (cost=0.14..0.27 rows=1 width=2) (actual time=0.002..0.002 rows=1 loops=4)
                                Index Cond: (sensor_type_id = s.sensor_type_id)
                                Heap Fetches: 4
                                Buffers: shared hit=8
              ->  Memoize  (cost=0.15..0.28 rows=1 width=2) (actual time=0.001..0.001 rows=1 loops=16)
                    Cache Key: s.district_id
                    Cache Mode: logical
                    Hits: 11  Misses: 5  Evictions: 0  Overflows: 0  Memory Usage: 1kB
                    Buffers: shared hit=10
                    ->  Index Only Scan using district_pkey on district d  (cost=0.14..0.27 rows=1 width=2) (actual time=0.001..0.001 rows=1 loops=5)
                          Index Cond: (district_id = s.district_id)
                          Heap Fetches: 5
                          Buffers: shared hit=10
Planning:
  Buffers: shared hit=16
Planning Time: 0.741 ms
Execution Time: 0.179 ms
```
</details>

### Q5 — Top autonomous trips by CO2 saved

- **Baseline:** `26.12 ms` (planning `1.79 ms`, shared hit `999`, read `0`)
- **Optimized:** `25.90 ms` (planning `4.00 ms`, shared hit `999`, read `0`)

<details><summary>Baseline EXPLAIN plan</summary>

```text
Limit  (cost=1586.57..1586.63 rows=25 width=2139) (actual time=25.821..25.829 rows=25 loops=1)
  Buffers: shared hit=63
  ->  Sort  (cost=1586.57..1596.57 rows=4000 width=2139) (actual time=25.819..25.827 rows=25 loops=1)
        Sort Key: (dense_rank() OVER (?)), t.departed_at DESC
        Sort Method: top-N heapsort  Memory: 37kB
        Buffers: shared hit=63
        ->  WindowAgg  (cost=1007.25..1347.25 rows=4000 width=2139) (actual time=16.113..23.331 rows=4000 loops=1)
              Buffers: shared hit=63
              ->  Sort  (cost=1007.25..1017.25 rows=4000 width=1939) (actual time=16.104..16.219 rows=4000 loops=1)
                    Sort Key: (round(((t.distance_km * (bf.g_co2_per_km - vf.g_co2_per_km)) / 1000.0), 4)) DESC, t.distance_km DESC
                    Sort Method: quicksort  Memory: 1285kB
                    Buffers: shared hit=63
                    ->  WindowAgg  (cost=627.94..767.94 rows=4000 width=1939) (actual time=12.467..14.069 rows=4000 loops=1)
                          Buffers: shared hit=63
                          ->  Sort  (cost=627.94..637.94 rows=4000 width=1931) (actual time=12.460..12.670 rows=4000 loops=1)
                                Sort Key: (round((bf.g_co2_per_km - vf.g_co2_per_km), 3)) DESC, (round(((t.distance_km * (bf.g_co2_per_km - vf.g_co2_per_km)) / 1000.0), 4)) DESC
                                Sort Method: quicksort  Memory: 1254kB
                                Buffers: shared hit=63
                                ->  Hash Join  (cost=138.38..388.62 rows=4000 width=1931) (actual time=0.177..6.929 rows=4000 loops=1)
                                      Hash Cond: (t.baseline_factor_id = bf.factor_id)
                                      Buffers: shared hit=63
                                      ->  Hash Join  (cost=123.42..302.97 rows=4000 width=1857) (actual time=0.157..4.376 rows=4000 loops=1)
                                            Hash Cond: (t.vehicle_factor_id = vf.factor_id)
                                            Buffers: shared hit=62
                                            ->  Hash Join  (cost=108.47..277.32 rows=4000 width=1845) (actual time=0.147..3.828 rows=4000 loops=1)
                                                  Hash Cond: (dest.district_id = dd.district_id)
                                                  Buffers: shared hit=61
                                                  ->  Hash Join  (cost=93.97..252.10 rows=4000 width=1629) (actual time=0.135..3.291 rows=4000 loops=1)
                                                        Hash Cond: (t.destination_station_id = dest.station_id)
                                                        Buffers: shared hit=60
                                                        ->  Hash Join  (cost=79.47..226.88 rows=4000 width=1287) (actual time=0.122..2.772 rows=4000 loops=1)
                                                              Hash Cond: (orig.district_id = od.district_id)
                                                              Buffers: shared hit=59
                                                              ->  Hash Join  (cost=64.97..201.65 rows=4000 width=1071) (actual time=0.070..2.261 rows=4000 loops=1)
                                                                    Hash Cond: (t.origin_station_id = orig.station_id)
                                                                    Buffers: shared hit=58
                                                                    ->  Hash Join  (cost=50.47..176.43 rows=4000 width=729) (actual time=0.042..1.761 rows=4000 loops=1)
                                                                          Hash Cond: (v.energy_type_id = et.energy_type_id)
                                                                          Buffers: shared hit=57
                                                                          ->  Hash Join  (cost=34.17..149.48 rows=4000 width=474) (actual time=0.029..1.309 rows=4000 loops=1)
                                                                                Hash Cond: (v.vehicle_type_id = vt.vehicle_type_id)
                                                                                Buffers: shared hit=56
                                                                                ->  Hash Join  (cost=19.00..123.61 rows=4000 width=160) (actual time=0.020..0.856 rows=4000 loops=1)
                                                                                      Hash Cond: (t.vehicle_id = v.vehicle_id)
                                                                                      Buffers: shared hit=55
                                                                                      ->  Seq Scan on vehicle_trip t  (cost=0.00..94.00 rows=4000 width=78) (actual time=0.002..0.230 rows=4000 loops=1)
                                                                                            Buffers: shared hit=54
                                                                                      ->  Hash  (cost=14.00..14.00 rows=400 width=98) (actual time=0.009..0.010 rows=24 loops=1)
                                                                                            Buckets: 1024  Batches: 1  Memory Usage: 10kB
                                                                                            Buffers: shared hit=1
                                                                                            ->  Seq Scan on autonomous_vehicle v  (cost=0.00..14.00 rows=400 width=98) (actual time=0.002..0.003 rows=24 loops=1)
                                                                                                  Buffers: shared hit=1
                                                                                ->  Hash  (cost=12.30..12.30 rows=230 width=318) (actual time=0.005..0.005 rows=5 loops=1)
                                                                                      Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                      Buffers: shared hit=1
                                                                                      ->  Seq Scan on vehicle_type vt  (cost=0.00..12.30 rows=230 width=318) (actual time=0.002..0.002 rows=5 loops=1)
                                                                                            Buffers: shared hit=1
                                                                          ->  Hash  (cost=12.80..12.80 rows=280 width=259) (actual time=0.006..0.006 rows=5 loops=1)
                                                                                Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                Buffers: shared hit=1
                                                                                ->  Seq Scan on energy_type et  (cost=0.00..12.80 rows=280 width=259) (actual time=0.002..0.002 rows=5 loops=1)
                                                                                      Buffers: shared hit=1
                                                                    ->  Hash  (cost=12.00..12.00 rows=200 width=346) (actual time=0.016..0.016 rows=18 loops=1)
                                                                          Buckets: 1024  Batches: 1  Memory Usage: 10kB
                                                                          Buffers: shared hit=1
                                                                          ->  Seq Scan on urban_station orig  (cost=0.00..12.00 rows=200 width=346) (actual time=0.003..0.004 rows=18 loops=1)
                                                                                Buffers: shared hit=1
                                                              ->  Hash  (cost=12.00..12.00 rows=200 width=220) (actual time=0.017..0.017 rows=6 loops=1)
                                                                    Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                    Buffers: shared hit=1
                                                                    ->  Seq Scan on district od  (cost=0.00..12.00 rows=200 width=220) (actual time=0.006..0.007 rows=6 loops=1)
                                                                          Buffers: shared hit=1
                                                        ->  Hash  (cost=12.00..12.00 rows=200 width=346) (actual time=0.008..0.008 rows=18 loops=1)
                                                              Buckets: 1024  Batches: 1  Memory Usage: 10kB
                                                              Buffers: shared hit=1
                                                              ->  Seq Scan on urban_station dest  (cost=0.00..12.00 rows=200 width=346) (actual time=0.002..0.003 rows=18 loops=1)
                                                                    Buffers: shared hit=1
                                                  ->  Hash  (cost=12.00..12.00 rows=200 width=220) (actual time=0.007..0.007 rows=6 loops=1)
                                                        Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                        Buffers: shared hit=1
                                                        ->  Seq Scan on district dd  (cost=0.00..12.00 rows=200 width=220) (actual time=0.002..0.003 rows=6 loops=1)
                                                              Buffers: shared hit=1
                                            ->  Hash  (cost=12.20..12.20 rows=220 width=20) (actual time=0.005..0.005 rows=10 loops=1)
                                                  Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                  Buffers: shared hit=1
                                                  ->  Seq Scan on emission_factor vf  (cost=0.00..12.20 rows=220 width=20) (actual time=0.001..0.001 rows=10 loops=1)
                                                        Buffers: shared hit=1
                                      ->  Hash  (cost=12.20..12.20 rows=220 width=18) (actual time=0.011..0.011 rows=10 loops=1)
                                            Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                            Buffers: shared hit=1
                                            ->  Seq Scan on emission_factor bf  (cost=0.00..12.20 rows=220 width=18) (actual time=0.005..0.006 rows=10 loops=1)
                                                  Buffers: shared hit=1
Planning:
  Buffers: shared hit=18
Planning Time: 1.793 ms
Execution Time: 26.120 ms
```
</details>

<details><summary>Optimized EXPLAIN plan</summary>

```text
Limit  (cost=1586.57..1586.63 rows=25 width=2139) (actual time=25.584..25.594 rows=25 loops=1)
  Buffers: shared hit=63
  ->  Sort  (cost=1586.57..1596.57 rows=4000 width=2139) (actual time=25.583..25.591 rows=25 loops=1)
        Sort Key: (dense_rank() OVER (?)), t.departed_at DESC
        Sort Method: top-N heapsort  Memory: 37kB
        Buffers: shared hit=63
        ->  WindowAgg  (cost=1007.25..1347.25 rows=4000 width=2139) (actual time=15.960..23.107 rows=4000 loops=1)
              Buffers: shared hit=63
              ->  Sort  (cost=1007.25..1017.25 rows=4000 width=1939) (actual time=15.951..16.069 rows=4000 loops=1)
                    Sort Key: (round(((t.distance_km * (bf.g_co2_per_km - vf.g_co2_per_km)) / 1000.0), 4)) DESC, t.distance_km DESC
                    Sort Method: quicksort  Memory: 1285kB
                    Buffers: shared hit=63
                    ->  WindowAgg  (cost=627.94..767.94 rows=4000 width=1939) (actual time=12.347..13.950 rows=4000 loops=1)
                          Buffers: shared hit=63
                          ->  Sort  (cost=627.94..637.94 rows=4000 width=1931) (actual time=12.339..12.532 rows=4000 loops=1)
                                Sort Key: (round((bf.g_co2_per_km - vf.g_co2_per_km), 3)) DESC, (round(((t.distance_km * (bf.g_co2_per_km - vf.g_co2_per_km)) / 1000.0), 4)) DESC
                                Sort Method: quicksort  Memory: 1254kB
                                Buffers: shared hit=63
                                ->  Hash Join  (cost=138.38..388.62 rows=4000 width=1931) (actual time=0.121..6.827 rows=4000 loops=1)
                                      Hash Cond: (t.baseline_factor_id = bf.factor_id)
                                      Buffers: shared hit=63
                                      ->  Hash Join  (cost=123.42..302.97 rows=4000 width=1857) (actual time=0.101..4.298 rows=4000 loops=1)
                                            Hash Cond: (t.vehicle_factor_id = vf.factor_id)
                                            Buffers: shared hit=62
                                            ->  Hash Join  (cost=108.47..277.32 rows=4000 width=1845) (actual time=0.091..3.777 rows=4000 loops=1)
                                                  Hash Cond: (dest.district_id = dd.district_id)
                                                  Buffers: shared hit=61
                                                  ->  Hash Join  (cost=93.97..252.10 rows=4000 width=1629) (actual time=0.077..3.231 rows=4000 loops=1)
                                                        Hash Cond: (t.destination_station_id = dest.station_id)
                                                        Buffers: shared hit=60
                                                        ->  Hash Join  (cost=79.47..226.88 rows=4000 width=1287) (actual time=0.064..2.682 rows=4000 loops=1)
                                                              Hash Cond: (orig.district_id = od.district_id)
                                                              Buffers: shared hit=59
                                                              ->  Hash Join  (cost=64.97..201.65 rows=4000 width=1071) (actual time=0.056..2.245 rows=4000 loops=1)
                                                                    Hash Cond: (t.origin_station_id = orig.station_id)
                                                                    Buffers: shared hit=58
                                                                    ->  Hash Join  (cost=50.47..176.43 rows=4000 width=729) (actual time=0.040..1.781 rows=4000 loops=1)
                                                                          Hash Cond: (v.energy_type_id = et.energy_type_id)
                                                                          Buffers: shared hit=57
                                                                          ->  Hash Join  (cost=34.17..149.48 rows=4000 width=474) (actual time=0.029..1.314 rows=4000 loops=1)
                                                                                Hash Cond: (v.vehicle_type_id = vt.vehicle_type_id)
                                                                                Buffers: shared hit=56
                                                                                ->  Hash Join  (cost=19.00..123.61 rows=4000 width=160) (actual time=0.019..0.869 rows=4000 loops=1)
                                                                                      Hash Cond: (t.vehicle_id = v.vehicle_id)
                                                                                      Buffers: shared hit=55
                                                                                      ->  Seq Scan on vehicle_trip t  (cost=0.00..94.00 rows=4000 width=78) (actual time=0.002..0.227 rows=4000 loops=1)
                                                                                            Buffers: shared hit=54
                                                                                      ->  Hash  (cost=14.00..14.00 rows=400 width=98) (actual time=0.009..0.010 rows=24 loops=1)
                                                                                            Buckets: 1024  Batches: 1  Memory Usage: 10kB
                                                                                            Buffers: shared hit=1
                                                                                            ->  Seq Scan on autonomous_vehicle v  (cost=0.00..14.00 rows=400 width=98) (actual time=0.003..0.004 rows=24 loops=1)
                                                                                                  Buffers: shared hit=1
                                                                                ->  Hash  (cost=12.30..12.30 rows=230 width=318) (actual time=0.005..0.006 rows=5 loops=1)
                                                                                      Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                      Buffers: shared hit=1
                                                                                      ->  Seq Scan on vehicle_type vt  (cost=0.00..12.30 rows=230 width=318) (actual time=0.002..0.002 rows=5 loops=1)
                                                                                            Buffers: shared hit=1
                                                                          ->  Hash  (cost=12.80..12.80 rows=280 width=259) (actual time=0.006..0.007 rows=5 loops=1)
                                                                                Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                Buffers: shared hit=1
                                                                                ->  Seq Scan on energy_type et  (cost=0.00..12.80 rows=280 width=259) (actual time=0.002..0.002 rows=5 loops=1)
                                                                                      Buffers: shared hit=1
                                                                    ->  Hash  (cost=12.00..12.00 rows=200 width=346) (actual time=0.006..0.007 rows=18 loops=1)
                                                                          Buckets: 1024  Batches: 1  Memory Usage: 10kB
                                                                          Buffers: shared hit=1
                                                                          ->  Seq Scan on urban_station orig  (cost=0.00..12.00 rows=200 width=346) (actual time=0.001..0.002 rows=18 loops=1)
                                                                                Buffers: shared hit=1
                                                              ->  Hash  (cost=12.00..12.00 rows=200 width=220) (actual time=0.004..0.004 rows=6 loops=1)
                                                                    Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                    Buffers: shared hit=1
                                                                    ->  Seq Scan on district od  (cost=0.00..12.00 rows=200 width=220) (actual time=0.000..0.001 rows=6 loops=1)
                                                                          Buffers: shared hit=1
                                                        ->  Hash  (cost=12.00..12.00 rows=200 width=346) (actual time=0.008..0.008 rows=18 loops=1)
                                                              Buckets: 1024  Batches: 1  Memory Usage: 10kB
                                                              Buffers: shared hit=1
                                                              ->  Seq Scan on urban_station dest  (cost=0.00..12.00 rows=200 width=346) (actual time=0.002..0.003 rows=18 loops=1)
                                                                    Buffers: shared hit=1
                                                  ->  Hash  (cost=12.00..12.00 rows=200 width=220) (actual time=0.006..0.007 rows=6 loops=1)
                                                        Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                        Buffers: shared hit=1
                                                        ->  Seq Scan on district dd  (cost=0.00..12.00 rows=200 width=220) (actual time=0.002..0.003 rows=6 loops=1)
                                                              Buffers: shared hit=1
                                            ->  Hash  (cost=12.20..12.20 rows=220 width=20) (actual time=0.006..0.006 rows=10 loops=1)
                                                  Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                  Buffers: shared hit=1
                                                  ->  Seq Scan on emission_factor vf  (cost=0.00..12.20 rows=220 width=20) (actual time=0.002..0.002 rows=10 loops=1)
                                                        Buffers: shared hit=1
                                      ->  Hash  (cost=12.20..12.20 rows=220 width=18) (actual time=0.011..0.011 rows=10 loops=1)
                                            Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                            Buffers: shared hit=1
                                            ->  Seq Scan on emission_factor bf  (cost=0.00..12.20 rows=220 width=18) (actual time=0.005..0.006 rows=10 loops=1)
                                                  Buffers: shared hit=1
Planning:
  Buffers: shared hit=18
Planning Time: 3.997 ms
Execution Time: 25.896 ms
```
</details>

### I1 — Traffic -> Pollution lag correlation (0-3h)

- **Baseline:** `60.66 ms` (planning `0.38 ms`, shared hit `32,014`, read `0`)
- **Optimized:** `153.32 ms` (planning `1.12 ms`, shared hit `51,119`, read `0`)

<details><summary>Baseline EXPLAIN plan</summary>

```text
HashAggregate  (cost=9188.56..9200.56 rows=800 width=22) (actual time=60.006..60.098 rows=24 loops=1)
  Group Key: p.district_id, "*VALUES*".column1
  Batches: 1  Memory Usage: 57kB
  Buffers: shared hit=2911
  CTE hourly_district
    ->  Finalize HashAggregate  (cost=6774.34..6866.24 rows=4595 width=34) (actual time=40.726..41.421 rows=6360 loops=1)
          Group Key: s.district_id, (date_trunc('hour'::text, sr.ts))
          Batches: 1  Memory Usage: 2257kB
          Buffers: shared hit=2911
          ->  Gather  (cost=6436.47..6740.55 rows=2703 width=106) (actual time=34.926..36.876 rows=12013 loops=1)
                Workers Planned: 1
                Workers Launched: 1
                Buffers: shared hit=2911
                ->  Partial HashAggregate  (cost=5436.47..5470.25 rows=2703 width=106) (actual time=30.413..31.221 rows=6006 loops=2)
                      Group Key: s.district_id, date_trunc('hour'::text, sr.ts)
                      Batches: 1  Memory Usage: 2257kB
                      Buffers: shared hit=2911
                      Worker 0:  Batches: 1  Memory Usage: 2257kB
                      ->  Hash Join  (cost=10.57..5382.41 rows=2703 width=116) (actual time=0.121..23.412 rows=37739 loops=2)
                            Hash Cond: (sr.sensor_id = s.sensor_id)
                            Buffers: shared hit=2911
                            ->  Hash Join  (cost=5.87..5363.60 rows=2703 width=130) (actual time=0.038..17.637 rows=37739 loops=2)
                                  Hash Cond: (sr.metric_type_id = mt.metric_type_id)
                                  Buffers: shared hit=2892
                                  ->  Parallel Seq Scan on sensor_reading_plain sr  (cost=0.00..4921.96 rows=162186 width=34) (actual time=0.007..10.491 rows=137752 loops=2)
                                        Filter: ((data_quality)::text = ANY ('{valid,recalibrated}'::text[]))
                                        Rows Removed by Filter: 1101
                                        Buffers: shared hit=2880
                                  ->  Hash  (cost=5.84..5.84 rows=3 width=100) (actual time=0.014..0.014 rows=3 loops=2)
                                        Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                        Buffers: shared hit=9
                                        ->  Bitmap Heap Scan on metric_type mt  (cost=2.66..5.84 rows=3 width=100) (actual time=0.010..0.011 rows=3 loops=2)
                                              Recheck Cond: ((code)::text = ANY ('{vehicle_flow_h,pm25,no2}'::text[]))
                                              Heap Blocks: exact=1
                                              Buffers: shared hit=9
                                              ->  Bitmap Index Scan on metric_type_code_key  (cost=0.00..2.66 rows=3 width=0) (actual time=0.007..0.007 rows=3 loops=2)
                                                    Index Cond: ((code)::text = ANY ('{vehicle_flow_h,pm25,no2}'::text[]))
                                                    Buffers: shared hit=7
                            ->  Hash  (cost=3.20..3.20 rows=120 width=18) (actual time=0.036..0.036 rows=120 loops=2)
                                  Buckets: 1024  Batches: 1  Memory Usage: 14kB
                                  Buffers: shared hit=4
                                  ->  Seq Scan on sensor s  (cost=0.00..3.20 rows=120 width=18) (actual time=0.011..0.019 rows=120 loops=2)
                                        Buffers: shared hit=4
  ->  Merge Join  (cost=1993.40..2301.31 rows=2101 width=30) (actual time=53.276..58.128 rows=21444 loops=1)
        Merge Cond: ((p.district_id = t.district_id) AND (((p.bucket - make_interval(0, 0, 0, 0, "*VALUES*".column1, 0, '0'::double precision))) = t.bucket))
        Buffers: shared hit=2911
        ->  Sort  (cost=1623.55..1669.50 rows=18380 width=30) (actual time=51.388..52.204 rows=25440 loops=1)
              Sort Key: p.district_id, ((p.bucket - make_interval(0, 0, 0, 0, "*VALUES*".column1, 0, '0'::double precision)))
              Sort Method: quicksort  Memory: 2557kB
              Buffers: shared hit=2911
              ->  Nested Loop  (cost=0.00..321.71 rows=18380 width=30) (actual time=40.744..45.482 rows=25440 loops=1)
                    Buffers: shared hit=2911
                    ->  CTE Scan on hourly_district p  (cost=0.00..91.90 rows=4595 width=26) (actual time=40.728..42.419 rows=6360 loops=1)
                          Filter: ((pm25 IS NOT NULL) OR (no2 IS NOT NULL))
                          Buffers: shared hit=2911
                    ->  Materialize  (cost=0.00..0.07 rows=4 width=4) (actual time=0.000..0.000 rows=4 loops=6360)
                          ->  Values Scan on "*VALUES*"  (cost=0.00..0.05 rows=4 width=4) (actual time=0.002..0.002 rows=4 loops=1)
        ->  Sort  (cost=369.85..381.28 rows=4572 width=18) (actual time=1.883..2.477 rows=21444 loops=1)
              Sort Key: t.district_id, t.bucket
              Sort Method: quicksort  Memory: 491kB
              ->  CTE Scan on hourly_district t  (cost=0.00..91.90 rows=4572 width=18) (actual time=0.002..0.384 rows=6360 loops=1)
                    Filter: (traffic_flow IS NOT NULL)
Planning:
  Buffers: shared hit=10
Planning Time: 0.382 ms
Execution Time: 60.655 ms
```
</details>

<details><summary>Optimized EXPLAIN plan</summary>

```text
GroupAggregate  (cost=11608.40..11655.83 rows=612 width=470) (actual time=148.965..152.679 rows=24 loops=1)
  Group Key: p.district_name, "*VALUES*".column1, p.district_id, p.district_code
  Buffers: shared hit=3310
  CTE hourly_district
    ->  Finalize GroupAggregate  (cost=9998.61..10398.29 rows=2480 width=334) (actual time=44.756..115.854 rows=6360 loops=1)
          Group Key: s.district_id, d.code, d.name, "*SELECT* 2".bucket
          Buffers: shared hit=3310
          ->  Gather Merge  (cost=9998.61..10318.73 rows=2066 width=406) (actual time=44.748..110.074 rows=15763 loops=1)
                Workers Planned: 2
                Workers Launched: 2
                Buffers: shared hit=3310
                ->  Partial GroupAggregate  (cost=8998.59..9080.24 rows=1033 width=406) (actual time=40.106..67.387 rows=5254 loops=3)
                      Group Key: s.district_id, d.code, d.name, "*SELECT* 2".bucket
                      Buffers: shared hit=3310
                      ->  Incremental Sort  (cost=8998.59..9044.08 rows=1033 width=416) (actual time=40.094..62.096 rows=25159 loops=3)
                            Sort Key: s.district_id, d.code, d.name, "*SELECT* 2".bucket
                            Presorted Key: s.district_id
                            Full-sort Groups: 6  Sort Method: quicksort  Average Memory: 29kB  Peak Memory: 29kB
                            Pre-sorted Groups: 6  Sort Method: quicksort  Average Memory: 603kB  Peak Memory: 630kB
                            Buffers: shared hit=3310
                            Worker 0:  Full-sort Groups: 6  Sort Method: quicksort  Average Memory: 29kB  Peak Memory: 29kB
                              Pre-sorted Groups: 6  Sort Method: quicksort  Average Memory: 415kB  Peak Memory: 433kB
                            Worker 1:  Full-sort Groups: 6  Sort Method: quicksort  Average Memory: 29kB  Peak Memory: 29kB
                              Pre-sorted Groups: 6  Sort Method: quicksort  Average Memory: 412kB  Peak Memory: 433kB
                            ->  Merge Join  (cost=8998.44..9014.94 rows=1033 width=416) (actual time=35.075..38.697 rows=25159 loops=3)
                                  Merge Cond: (s.district_id = d.district_id)
                                  Buffers: shared hit=3214
                                  ->  Sort  (cost=8978.80..8981.38 rows=1033 width=116) (actual time=35.015..36.428 rows=25159 loops=3)
                                        Sort Key: s.district_id
                                        Sort Method: quicksort  Memory: 2318kB
                                        Buffers: shared hit=3211
                                        Worker 0:  Sort Method: quicksort  Memory: 1961kB
                                        Worker 1:  Sort Method: quicksort  Memory: 1958kB
                                        ->  Hash Join  (cost=10.57..8927.08 rows=1033 width=116) (actual time=0.140..31.219 rows=25159 loops=3)
                                              Hash Cond: ("*SELECT* 2".sensor_id = s.sensor_id)
                                              Buffers: shared hit=3211
                                              ->  Hash Join  (cost=5.87..8917.76 rows=1722 width=130) (actual time=0.077..28.955 rows=25159 loops=3)
                                                    Hash Cond: ("*SELECT* 2".metric_type_id = mt.metric_type_id)
                                                    Buffers: shared hit=3181
                                                    ->  Parallel Append  (cost=0.00..8604.17 rows=114795 width=34) (actual time=0.031..23.772 rows=91835 loops=3)
                                                          Buffers: shared hit=3143
                                                          ->  Subquery Scan on "*SELECT* 2"  (cost=2.53..2.57 rows=1 width=34) (actual time=0.040..0.042 rows=0 loops=1)
                                                                Buffers: shared hit=11
                                                                ->  GroupAggregate  (cost=2.53..2.56 rows=1 width=54) (actual time=0.040..0.042 rows=0 loops=1)
                                                                      Group Key: (time_bucket('01:00:00'::interval, _hyper_6_21_chunk.ts)), _hyper_6_21_chunk.sensor_id, _hyper_6_21_chunk.metric_type_id
                                                                      Buffers: shared hit=11
                                                                      ->  Sort  (cost=2.53..2.53 rows=1 width=34) (actual time=0.040..0.041 rows=0 loops=1)
                                                                            Sort Key: (time_bucket('01:00:00'::interval, _hyper_6_21_chunk.ts)), _hyper_6_21_chunk.sensor_id, _hyper_6_21_chunk.metric_type_id
                                                                            Buffers: shared hit=11
                                                                            Worker 1:  Sort Method: quicksort  Memory: 25kB
                                                                            ->  Result  (cost=0.29..2.52 rows=1 width=34) (actual time=0.012..0.012 rows=0 loops=1)
                                                                                  Buffers: shared hit=3
                                                                                  ->  Index Scan using _hyper_6_21_chunk_sensor_reading_ts_idx on _hyper_6_21_chunk  (cost=0.29..2.51 rows=1 width=34) (actual time=0.011..0.011 rows=0 loops=1)
                                                                                        Index Cond: (ts >= '2026-12-22 13:00:00+00'::timestamp with time zone)
                                                                                        Filter: ((data_quality)::text = ANY ('{valid,recalibrated}'::text[]))
                                                                                        Buffers: shared hit=3
                                                          ->  Subquery Scan on "*SELECT* 1"  (cost=0.00..8027.62 rows=114794 width=34) (actual time=0.017..19.868 rows=91835 loops=3)
                                                                Buffers: shared hit=3132
                                                                ->  Result  (cost=0.00..6879.68 rows=114794 width=54) (actual time=0.016..15.064 rows=91835 loops=3)
                                                                      Buffers: shared hit=3132
                                                                      ->  Parallel Append  (cost=0.00..5731.74 rows=114794 width=34) (actual time=0.016..10.032 rows=91835 loops=3)
                                                                            Buffers: shared hit=3132
                                                                            ->  Parallel Seq Scan on _hyper_10_114_chunk  (cost=0.00..3071.44 rows=96515 width=34) (actual time=0.008..3.607 rows=54692 loops=3)
                                                                                  Filter: (bucket < '2026-12-22 13:00:00+00'::timestamp with time zone)
                                                                                  Buffers: shared hit=1865
                                                                            ->  Parallel Seq Scan on _hyper_10_115_chunk  (cost=0.00..2073.38 rows=65151 width=34) (actual time=0.022..3.721 rows=55378 loops=2)
                                                                                  Filter: (bucket < '2026-12-22 13:00:00+00'::timestamp with time zone)
                                                                                  Buffers: shared hit=1259
                                                                            ->  Parallel Seq Scan on _hyper_10_116_chunk  (cost=0.00..12.95 rows=396 width=34) (actual time=0.003..0.056 rows=673 loops=1)
                                                                                  Filter: (bucket < '2026-12-22 13:00:00+00'::timestamp with time zone)
                                                                                  Buffers: shared hit=8
                                                    ->  Hash  (cost=5.84..5.84 rows=3 width=100) (actual time=0.015..0.015 rows=3 loops=3)
                                                          Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                          Buffers: shared hit=14
                                                          ->  Bitmap Heap Scan on metric_type mt  (cost=2.66..5.84 rows=3 width=100) (actual time=0.010..0.011 rows=3 loops=3)
                                                                Recheck Cond: ((code)::text = ANY ('{vehicle_flow_h,pm25,no2}'::text[]))
                                                                Heap Blocks: exact=1
                                                                Buffers: shared hit=14
                                                                ->  Bitmap Index Scan on metric_type_code_key  (cost=0.00..2.66 rows=3 width=0) (actual time=0.007..0.008 rows=3 loops=3)
                                                                      Index Cond: ((code)::text = ANY ('{vehicle_flow_h,pm25,no2}'::text[]))
                                                                      Buffers: shared hit=11
                                              ->  Hash  (cost=3.20..3.20 rows=120 width=18) (actual time=0.034..0.035 rows=120 loops=3)
                                                    Buckets: 1024  Batches: 1  Memory Usage: 14kB
                                                    Buffers: shared hit=6
                                                    ->  Seq Scan on sensor s  (cost=0.00..3.20 rows=120 width=18) (actual time=0.010..0.018 rows=120 loops=3)
                                                          Buffers: shared hit=6
                                  ->  Sort  (cost=19.64..20.14 rows=200 width=302) (actual time=0.057..0.058 rows=6 loops=3)
                                        Sort Key: d.district_id
                                        Sort Method: quicksort  Memory: 25kB
                                        Buffers: shared hit=3
                                        Worker 0:  Sort Method: quicksort  Memory: 25kB
                                        Worker 1:  Sort Method: quicksort  Memory: 25kB
                                        ->  Seq Scan on district d  (cost=0.00..12.00 rows=200 width=302) (actual time=0.015..0.016 rows=6 loops=3)
                                              Buffers: shared hit=3
  ->  Sort  (cost=1210.11..1211.64 rows=612 width=330) (actual time=148.775..149.379 rows=21444 loops=1)
        Sort Key: p.district_name, "*VALUES*".column1, p.district_id, p.district_code
        Sort Method: quicksort  Memory: 2444kB
        Buffers: shared hit=1179
        ->  Merge Join  (cost=1020.82..1181.79 rows=612 width=330) (actual time=137.387..142.269 rows=21444 loops=1)
              Merge Cond: ((p.district_id = t.district_id) AND (((p.bucket - make_interval(0, 0, 0, 0, "*VALUES*".column1, 0, '0'::double precision))) = t.bucket))
              Buffers: shared hit=1179
              ->  Sort  (cost=832.16..856.96 rows=9920 width=330) (actual time=136.358..137.041 rows=25440 loops=1)
                    Sort Key: p.district_id, ((p.bucket - make_interval(0, 0, 0, 0, "*VALUES*".column1, 0, '0'::double precision)))
                    Sort Method: quicksort  Memory: 3054kB
                    Buffers: shared hit=1179
                    ->  Nested Loop  (cost=0.00..173.66 rows=9920 width=330) (actual time=44.770..122.026 rows=25440 loops=1)
                          Buffers: shared hit=1179
                          ->  CTE Scan on hourly_district p  (cost=0.00..49.60 rows=2480 width=326) (actual time=44.762..118.020 rows=6360 loops=1)
                                Filter: ((pm25 IS NOT NULL) OR (no2 IS NOT NULL))
                                Buffers: shared hit=1179
                          ->  Materialize  (cost=0.00..0.07 rows=4 width=4) (actual time=0.000..0.000 rows=4 loops=6360)
                                ->  Values Scan on "*VALUES*"  (cost=0.00..0.05 rows=4 width=4) (actual time=0.002..0.002 rows=4 loops=1)
              ->  Sort  (cost=188.66..194.83 rows=2468 width=18) (actual time=1.023..1.536 rows=21444 loops=1)
                    Sort Key: t.district_id, t.bucket
                    Sort Method: quicksort  Memory: 491kB
                    ->  CTE Scan on hourly_district t  (cost=0.00..49.60 rows=2468 width=18) (actual time=0.002..0.411 rows=6360 loops=1)
                          Filter: (traffic_flow IS NOT NULL)
Planning:
  Buffers: shared hit=90
Planning Time: 1.118 ms
Execution Time: 153.324 ms
```
</details>

### I2 — Maintenance MTBF, MTTR & ROI

- **Baseline:** `0.92 ms` (planning `0.83 ms`, shared hit `121`, read `0`)
- **Optimized:** `1.34 ms` (planning `0.87 ms`, shared hit `447`, read `0`)

<details><summary>Baseline EXPLAIN plan</summary>

```text
GroupAggregate  (cost=81.11..100.55 rows=169 width=558) (actual time=0.548..0.792 rows=15 loops=1)
  Group Key: sequenced.sensor_type_code, sequenced.nature, sequenced.sensor_type_label
  Buffers: shared hit=9
  ->  Sort  (cost=81.11..81.53 rows=169 width=432) (actual time=0.520..0.529 rows=169 loops=1)
        Sort Key: sequenced.sensor_type_code, sequenced.nature, sequenced.sensor_type_label
        Sort Method: quicksort  Memory: 45kB
        Buffers: shared hit=9
        ->  Subquery Scan on sequenced  (cost=68.10..74.86 rows=169 width=432) (actual time=0.336..0.441 rows=169 loops=1)
              Buffers: shared hit=9
              ->  WindowAgg  (cost=68.10..73.17 rows=169 width=464) (actual time=0.335..0.430 rows=169 loops=1)
                    Buffers: shared hit=9
                    ->  Sort  (cost=68.10..68.52 rows=169 width=408) (actual time=0.332..0.338 rows=169 loops=1)
                          Sort Key: ve.sensor_id, ve.started_at
                          Sort Method: quicksort  Memory: 45kB
                          Buffers: shared hit=9
                          ->  Subquery Scan on ve  (cost=49.55..61.84 rows=169 width=408) (actual time=0.095..0.264 rows=169 loops=1)
                                Buffers: shared hit=9
                                ->  Hash Join  (cost=49.55..60.15 rows=169 width=1270) (actual time=0.094..0.254 rows=169 loops=1)
                                      Hash Cond: (i.cost_ref_id = cr.cost_ref_id)
                                      Buffers: shared hit=9
                                      ->  Hash Join  (cost=34.83..42.44 rows=169 width=314) (actual time=0.070..0.138 rows=169 loops=1)
                                            Hash Cond: (s.district_id = d.district_id)
                                            Buffers: shared hit=8
                                            ->  Hash Join  (cost=20.32..27.48 rows=169 width=316) (actual time=0.059..0.112 rows=169 loops=1)
                                                  Hash Cond: (s.sensor_type_id = st.sensor_type_id)
                                                  Buffers: shared hit=7
                                                  ->  Hash Join  (cost=4.70..11.40 rows=169 width=62) (actual time=0.034..0.071 rows=169 loops=1)
                                                        Hash Cond: (i.sensor_id = s.sensor_id)
                                                        Buffers: shared hit=6
                                                        ->  Seq Scan on intervention i  (cost=0.00..6.25 rows=169 width=74) (actual time=0.005..0.023 rows=169 loops=1)
                                                              Filter: ((status)::text <> 'cancelled'::text)
                                                              Rows Removed by Filter: 11
                                                              Buffers: shared hit=4
                                                        ->  Hash  (cost=3.20..3.20 rows=120 width=20) (actual time=0.023..0.024 rows=120 loops=1)
                                                              Buckets: 1024  Batches: 1  Memory Usage: 15kB
                                                              Buffers: shared hit=2
                                                              ->  Seq Scan on sensor s  (cost=0.00..3.20 rows=120 width=20) (actual time=0.003..0.009 rows=120 loops=1)
                                                                    Buffers: shared hit=2
                                                  ->  Hash  (cost=12.50..12.50 rows=250 width=258) (actual time=0.019..0.019 rows=5 loops=1)
                                                        Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                        Buffers: shared hit=1
                                                        ->  Seq Scan on sensor_type st  (cost=0.00..12.50 rows=250 width=258) (actual time=0.014..0.014 rows=5 loops=1)
                                                              Buffers: shared hit=1
                                            ->  Hash  (cost=12.00..12.00 rows=200 width=2) (actual time=0.006..0.006 rows=6 loops=1)
                                                  Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                  Buffers: shared hit=1
                                                  ->  Seq Scan on district d  (cost=0.00..12.00 rows=200 width=2) (actual time=0.002..0.002 rows=6 loops=1)
                                                        Buffers: shared hit=1
                                      ->  Hash  (cost=12.10..12.10 rows=210 width=36) (actual time=0.014..0.014 rows=10 loops=1)
                                            Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                            Buffers: shared hit=1
                                            ->  Seq Scan on maintenance_cost_ref cr  (cost=0.00..12.10 rows=210 width=36) (actual time=0.006..0.007 rows=10 loops=1)
                                                  Buffers: shared hit=1
Planning:
  Buffers: shared hit=23
Planning Time: 0.835 ms
Execution Time: 0.921 ms
```
</details>

<details><summary>Optimized EXPLAIN plan</summary>

```text
GroupAggregate  (cost=51.89..71.33 rows=169 width=558) (actual time=0.979..1.200 rows=15 loops=1)
  Group Key: sequenced.sensor_type_code, sequenced.nature, sequenced.sensor_type_label
  Buffers: shared hit=38
  ->  Sort  (cost=51.89..52.31 rows=169 width=432) (actual time=0.950..0.959 rows=169 loops=1)
        Sort Key: sequenced.sensor_type_code, sequenced.nature, sequenced.sensor_type_label
        Sort Method: quicksort  Memory: 45kB
        Buffers: shared hit=38
        ->  Subquery Scan on sequenced  (cost=38.88..45.64 rows=169 width=432) (actual time=0.357..0.863 rows=169 loops=1)
              Buffers: shared hit=38
              ->  WindowAgg  (cost=38.88..43.95 rows=169 width=464) (actual time=0.357..0.848 rows=169 loops=1)
                    Buffers: shared hit=38
                    ->  Sort  (cost=38.88..39.30 rows=169 width=408) (actual time=0.351..0.363 rows=169 loops=1)
                          Sort Key: ve.sensor_id, ve.started_at
                          Sort Method: quicksort  Memory: 45kB
                          Buffers: shared hit=38
                          ->  Subquery Scan on ve  (cost=14.34..32.62 rows=169 width=408) (actual time=0.120..0.286 rows=169 loops=1)
                                Buffers: shared hit=38
                                ->  Nested Loop  (cost=14.34..30.93 rows=169 width=1270) (actual time=0.120..0.275 rows=169 loops=1)
                                      Buffers: shared hit=38
                                      ->  Hash Join  (cost=14.19..22.76 rows=169 width=314) (actual time=0.109..0.148 rows=169 loops=1)
                                            Hash Cond: (i.sensor_id = s.sensor_id)
                                            Buffers: shared hit=28
                                            ->  Seq Scan on intervention i  (cost=0.00..6.25 rows=169 width=74) (actual time=0.005..0.022 rows=169 loops=1)
                                                  Filter: ((status)::text <> 'cancelled'::text)
                                                  Rows Removed by Filter: 11
                                                  Buffers: shared hit=4
                                            ->  Hash  (cost=12.69..12.69 rows=120 width=272) (actual time=0.098..0.099 rows=120 loops=1)
                                                  Buckets: 1024  Batches: 1  Memory Usage: 18kB
                                                  Buffers: shared hit=24
                                                  ->  Nested Loop  (cost=0.31..12.69 rows=120 width=272) (actual time=0.021..0.080 rows=120 loops=1)
                                                        Buffers: shared hit=24
                                                        ->  Nested Loop  (cost=0.15..7.82 rows=120 width=274) (actual time=0.013..0.047 rows=120 loops=1)
                                                              Buffers: shared hit=12
                                                              ->  Seq Scan on sensor s  (cost=0.00..3.20 rows=120 width=20) (actual time=0.002..0.007 rows=120 loops=1)
                                                                    Buffers: shared hit=2
                                                              ->  Memoize  (cost=0.15..0.28 rows=1 width=258) (actual time=0.000..0.000 rows=1 loops=120)
                                                                    Cache Key: s.sensor_type_id
                                                                    Cache Mode: logical
                                                                    Hits: 115  Misses: 5  Evictions: 0  Overflows: 0  Memory Usage: 1kB
                                                                    Buffers: shared hit=10
                                                                    ->  Index Scan using sensor_type_pkey on sensor_type st  (cost=0.14..0.27 rows=1 width=258) (actual time=0.002..0.002 rows=1 loops=5)
                                                                          Index Cond: (sensor_type_id = s.sensor_type_id)
                                                                          Buffers: shared hit=10
                                                        ->  Memoize  (cost=0.15..0.28 rows=1 width=2) (actual time=0.000..0.000 rows=1 loops=120)
                                                              Cache Key: s.district_id
                                                              Cache Mode: logical
                                                              Hits: 114  Misses: 6  Evictions: 0  Overflows: 0  Memory Usage: 1kB
                                                              Buffers: shared hit=12
                                                              ->  Index Only Scan using district_pkey on district d  (cost=0.14..0.27 rows=1 width=2) (actual time=0.002..0.002 rows=1 loops=6)
                                                                    Index Cond: (district_id = s.district_id)
                                                                    Heap Fetches: 6
                                                                    Buffers: shared hit=12
                                      ->  Memoize  (cost=0.15..0.25 rows=1 width=36) (actual time=0.000..0.000 rows=1 loops=169)
                                            Cache Key: i.cost_ref_id
                                            Cache Mode: logical
                                            Hits: 164  Misses: 5  Evictions: 0  Overflows: 0  Memory Usage: 1kB
                                            Buffers: shared hit=10
                                            ->  Index Scan using maintenance_cost_ref_pkey on maintenance_cost_ref cr  (cost=0.14..0.24 rows=1 width=36) (actual time=0.001..0.001 rows=1 loops=5)
                                                  Index Cond: (cost_ref_id = i.cost_ref_id)
                                                  Buffers: shared hit=10
Planning:
  Buffers: shared hit=23
Planning Time: 0.867 ms
Execution Time: 1.337 ms
```
</details>

### I3 — AI validation confusion matrix & calibration

- **Baseline:** `0.27 ms` (planning `0.37 ms`, shared hit `62`, read `0`)
- **Optimized:** `0.27 ms` (planning `0.36 ms`, shared hit `77`, read `0`)

<details><summary>Baseline EXPLAIN plan</summary>

```text
Sort  (cost=46.48..46.76 rows=111 width=516) (actual time=0.201..0.202 rows=6 loops=1)
  Sort Key: am.name, am.version, (CASE WHEN (av.confidence_score < 0.50) THEN '0.00-0.50'::text WHEN (av.confidence_score < 0.70) THEN '0.50-0.70'::text WHEN (av.confidence_score < 0.85) THEN '0.70-0.85'::text ELSE '0.85-1.00'::text END)
  Sort Method: quicksort  Memory: 25kB
  Buffers: shared hit=8
  ->  HashAggregate  (cost=36.88..42.71 rows=111 width=516) (actual time=0.187..0.193 rows=6 loops=1)
        Group Key: CASE WHEN (av.confidence_score < 0.50) THEN '0.00-0.50'::text WHEN (av.confidence_score < 0.70) THEN '0.50-0.70'::text WHEN (av.confidence_score < 0.85) THEN '0.70-0.85'::text ELSE '0.85-1.00'::text END, am.ai_model_id
        Batches: 1  Memory Usage: 24kB
        Buffers: shared hit=8
        ->  Hash Join  (cost=21.96..28.00 rows=111 width=452) (actual time=0.058..0.104 rows=133 loops=1)
              Hash Cond: (av.ai_model_id = am.ai_model_id)
              Buffers: shared hit=8
              ->  Hash Join  (cost=7.91..12.82 rows=111 width=26) (actual time=0.049..0.073 rows=133 loops=1)
                    Hash Cond: (av.intervention_id = i.intervention_id)
                    Buffers: shared hit=7
                    ->  Seq Scan on ai_validation av  (cost=0.00..4.50 rows=150 width=32) (actual time=0.003..0.010 rows=150 loops=1)
                          Buffers: shared hit=3
                    ->  Hash  (cost=6.25..6.25 rows=133 width=26) (actual time=0.043..0.043 rows=133 loops=1)
                          Buckets: 1024  Batches: 1  Memory Usage: 16kB
                          Buffers: shared hit=4
                          ->  Seq Scan on intervention i  (cost=0.00..6.25 rows=133 width=26) (actual time=0.003..0.020 rows=133 loops=1)
                                Filter: ((status)::text = ANY ('{validated,rejected}'::text[]))
                                Rows Removed by Filter: 47
                                Buffers: shared hit=4
              ->  Hash  (cost=11.80..11.80 rows=180 width=396) (actual time=0.006..0.006 rows=3 loops=1)
                    Buckets: 1024  Batches: 1  Memory Usage: 9kB
                    Buffers: shared hit=1
                    ->  Seq Scan on ai_model am  (cost=0.00..11.80 rows=180 width=396) (actual time=0.002..0.002 rows=3 loops=1)
                          Buffers: shared hit=1
Planning:
  Buffers: shared hit=18
Planning Time: 0.369 ms
Execution Time: 0.267 ms
```
</details>

<details><summary>Optimized EXPLAIN plan</summary>

```text
Sort  (cost=35.63..35.91 rows=111 width=516) (actual time=0.194..0.195 rows=6 loops=1)
  Sort Key: am.name, am.version, (CASE WHEN (av.confidence_score < 0.50) THEN '0.00-0.50'::text WHEN (av.confidence_score < 0.70) THEN '0.50-0.70'::text WHEN (av.confidence_score < 0.85) THEN '0.70-0.85'::text ELSE '0.85-1.00'::text END)
  Sort Method: quicksort  Memory: 25kB
  Buffers: shared hit=11
  ->  HashAggregate  (cost=26.03..31.86 rows=111 width=516) (actual time=0.180..0.186 rows=6 loops=1)
        Group Key: CASE WHEN (av.confidence_score < 0.50) THEN '0.00-0.50'::text WHEN (av.confidence_score < 0.70) THEN '0.50-0.70'::text WHEN (av.confidence_score < 0.85) THEN '0.70-0.85'::text ELSE '0.85-1.00'::text END, am.ai_model_id
        Batches: 1  Memory Usage: 24kB
        Buffers: shared hit=11
        ->  Nested Loop  (cost=8.07..17.15 rows=111 width=452) (actual time=0.060..0.122 rows=133 loops=1)
              Buffers: shared hit=11
              ->  Hash Join  (cost=7.91..12.82 rows=111 width=26) (actual time=0.051..0.075 rows=133 loops=1)
                    Hash Cond: (av.intervention_id = i.intervention_id)
                    Buffers: shared hit=7
                    ->  Seq Scan on ai_validation av  (cost=0.00..4.50 rows=150 width=32) (actual time=0.002..0.009 rows=150 loops=1)
                          Buffers: shared hit=3
                    ->  Hash  (cost=6.25..6.25 rows=133 width=26) (actual time=0.042..0.042 rows=133 loops=1)
                          Buckets: 1024  Batches: 1  Memory Usage: 16kB
                          Buffers: shared hit=4
                          ->  Seq Scan on intervention i  (cost=0.00..6.25 rows=133 width=26) (actual time=0.003..0.020 rows=133 loops=1)
                                Filter: ((status)::text = ANY ('{validated,rejected}'::text[]))
                                Rows Removed by Filter: 47
                                Buffers: shared hit=4
              ->  Memoize  (cost=0.15..0.26 rows=1 width=396) (actual time=0.000..0.000 rows=1 loops=133)
                    Cache Key: av.ai_model_id
                    Cache Mode: logical
                    Hits: 131  Misses: 2  Evictions: 0  Overflows: 0  Memory Usage: 1kB
                    Buffers: shared hit=4
                    ->  Index Scan using ai_model_pkey on ai_model am  (cost=0.14..0.25 rows=1 width=396) (actual time=0.003..0.003 rows=1 loops=2)
                          Index Cond: (ai_model_id = av.ai_model_id)
                          Buffers: shared hit=4
Planning:
  Buffers: shared hit=18
Planning Time: 0.356 ms
Execution Time: 0.266 ms
```
</details>

### I4 — Sensor anomaly & frozen-sensor detection (rolling 7d Z-score)

- **Baseline:** `2213.75 ms` (planning `0.21 ms`, shared hit `14,404`, read `11,207`)
- **Optimized:** `2705.09 ms` (planning `1.48 ms`, shared hit `48,151`, read `0`)

<details><summary>Baseline EXPLAIN plan</summary>

```text
Subquery Scan on rolling  (cost=15725.01..17668.98 rows=1333 width=50) (actual time=434.485..2211.669 rows=466 loops=1)
  Filter: ((rolling.r_cnt >= 12) AND (((COALESCE(rolling.r_std, '0'::double precision) < '1e-09'::double precision) AND (abs((rolling.avg_value - rolling.r_mean)) < '1e-09'::double precision) AND (abs((rolling.max_value - rolling.min_value)) < '1e-09'::double precision)) OR ((rolling.r_std > '0'::double precision) AND (abs(((rolling.avg_value - rolling.r_mean) / rolling.r_std)) > '3'::double precision))))
  Rows Removed by Filter: 275039
  Buffers: shared hit=2880, temp read=3358 written=4473
  ->  WindowAgg  (cost=15725.01..16488.71 rows=27771 width=74) (actual time=402.201..2191.640 rows=275505 loops=1)
        Buffers: shared hit=2880, temp read=3358 written=4473
        ->  Sort  (cost=15725.01..15794.44 rows=27771 width=50) (actual time=402.186..437.752 rows=275505 loops=1)
              Sort Key: sr.sensor_id, sr.metric_type_id, (date_trunc('hour'::text, sr.ts))
              Sort Method: external merge  Disk: 17800kB
              Buffers: shared hit=2880, temp read=3358 written=4473
              ->  HashAggregate  (cost=13258.77..13675.33 rows=27771 width=50) (actual time=133.786..232.286 rows=275505 loops=1)
                    Group Key: date_trunc('hour'::text, sr.ts), sr.sensor_id, sr.metric_type_id
                    Batches: 5  Memory Usage: 32817kB  Disk Usage: 11272kB
                    Buffers: shared hit=2880, temp read=1133 written=2247
                    ->  Seq Scan on sensor_reading_plain sr  (cost=0.00..9123.37 rows=275693 width=34) (actual time=0.009..57.840 rows=275505 loops=1)
                          Filter: (((data_quality)::text = ANY ('{valid,recalibrated}'::text[])) AND (ts >= (now() - '90 days'::interval)))
                          Rows Removed by Filter: 2202
                          Buffers: shared hit=2880
Planning:
  Buffers: shared hit=4
Planning Time: 0.207 ms
Execution Time: 2213.753 ms
```
</details>

<details><summary>Optimized EXPLAIN plan</summary>

```text
Subquery Scan on v_i4_sensor_anomalies  (cost=108728.39..110578.76 rows=148030 width=724) (actual time=2704.333..2704.499 rows=466 loops=1)
  Buffers: shared hit=3252
  ->  Sort  (cost=108728.39..109098.46 rows=148030 width=756) (actual time=2704.331..2704.461 rows=466 loops=1)
        Sort Key: rolling.bucket DESC, (abs(COALESCE(CASE WHEN ((rolling.rolling_stddev IS NOT NULL) AND (rolling.rolling_stddev > '0'::double precision)) THEN round((((rolling.avg_value - rolling.rolling_mean) / rolling.rolling_stddev))::numeric, 3) ELSE NULL::numeric END, '0'::numeric))) DESC
        Sort Method: quicksort  Memory: 94kB
        Buffers: shared hit=3252
        ->  Subquery Scan on rolling  (cost=16999.75..66973.57 rows=148030 width=756) (actual time=163.685..2703.842 rows=466 loops=1)
              Filter: (CASE WHEN ((rolling.rolling_samples >= 12) AND (COALESCE(rolling.rolling_stddev, '0'::double precision) < '1e-09'::double precision) AND (abs((rolling.avg_value - rolling.rolling_mean)) < '1e-09'::double precision) AND (abs((rolling.max_value - rolling.min_value)) < '1e-09'::double precision)) THEN 'frozen_sensor'::text WHEN ((rolling.rolling_samples >= 12) AND (rolling.rolling_stddev > '0'::double precision) AND (((rolling.avg_value - rolling.rolling_mean) / rolling.rolling_stddev) > '3'::double precision)) THEN 'high_spike'::text WHEN ((rolling.rolling_samples >= 12) AND (rolling.rolling_stddev > '0'::double precision) AND (((rolling.avg_value - rolling.rolling_mean) / rolling.rolling_stddev) < '-3'::double precision)) THEN 'low_spike'::text ELSE NULL::text END IS NOT NULL)
              Rows Removed by Filter: 275039
              Buffers: shared hit=3252
              ->  WindowAgg  (cost=16999.75..45468.30 rows=148774 width=614) (actual time=120.180..2668.975 rows=275505 loops=1)
                    Buffers: shared hit=3252
                    ->  Nested Loop  (cost=16999.75..41748.95 rows=148774 width=586) (actual time=120.167..316.390 rows=275505 loops=1)
                          Buffers: shared hit=3252
                          ->  Nested Loop  (cost=16999.60..38038.75 rows=148774 width=286) (actual time=120.155..255.374 rows=275505 loops=1)
                                Buffers: shared hit=3240
                                ->  Gather Merge  (cost=16999.44..34326.63 rows=148774 width=210) (actual time=120.125..191.472 rows=275505 loops=1)
                                      Workers Planned: 2
                                      Workers Launched: 2
                                      Buffers: shared hit=3230
                                      ->  Sort  (cost=15999.42..16154.39 rows=61989 width=210) (actual time=109.430..126.946 rows=91835 loops=3)
                                            Sort Key: "*SELECT* 2".sensor_id, "*SELECT* 2".metric_type_id, "*SELECT* 2".bucket
                                            Sort Method: quicksort  Memory: 12061kB
                                            Buffers: shared hit=3230
                                            Worker 0:  Sort Method: quicksort  Memory: 11349kB
                                            Worker 1:  Sort Method: quicksort  Memory: 11307kB
                                            ->  Hash Join  (cost=18.75..11065.18 rows=61989 width=210) (actual time=0.122..51.197 rows=91835 loops=3)
                                                  Hash Cond: ("*SELECT* 2".metric_type_id = mt.metric_type_id)
                                                  Buffers: shared hit=3192
                                                  ->  Hash Join  (cost=4.70..10866.50 rows=68877 width=54) (actual time=0.082..40.747 rows=91835 loops=3)
                                                        Hash Cond: ("*SELECT* 2".sensor_id = s.sensor_id)
                                                        Buffers: shared hit=3165
                                                        ->  Parallel Append  (cost=0.00..10427.38 rows=162063 width=50) (actual time=0.016..30.754 rows=91835 loops=3)
                                                              Buffers: shared hit=3135
                                                              ->  Subquery Scan on "*SELECT* 2"  (cost=2.54..2.58 rows=1 width=50) (actual time=0.024..0.027 rows=0 loops=1)
                                                                    Buffers: shared hit=3
                                                                    ->  GroupAggregate  (cost=2.54..2.57 rows=1 width=54) (actual time=0.024..0.026 rows=0 loops=1)
                                                                          Group Key: (time_bucket('01:00:00'::interval, sensor_reading.ts)), sensor_reading.sensor_id, sensor_reading.metric_type_id
                                                                          Buffers: shared hit=3
                                                                          ->  Sort  (cost=2.54..2.54 rows=1 width=34) (actual time=0.023..0.025 rows=0 loops=1)
                                                                                Sort Key: (time_bucket('01:00:00'::interval, sensor_reading.ts)), sensor_reading.sensor_id, sensor_reading.metric_type_id
                                                                                Buffers: shared hit=3
                                                                                Worker 1:  Sort Method: quicksort  Memory: 25kB
                                                                                ->  Result  (cost=0.29..2.53 rows=1 width=34) (actual time=0.014..0.015 rows=0 loops=1)
                                                                                      Buffers: shared hit=3
                                                                                      ->  Custom Scan (ChunkAppend) on sensor_reading  (cost=0.29..2.52 rows=1 width=34) (actual time=0.013..0.015 rows=0 loops=1)
                                                                                            Chunks excluded during startup: 0
                                                                                            Buffers: shared hit=3
                                                                                            ->  Index Scan using _hyper_6_21_chunk_sensor_reading_ts_idx on _hyper_6_21_chunk  (cost=0.29..2.52 rows=1 width=34) (actual time=0.013..0.013 rows=0 loops=1)
                                                                                                  Index Cond: (ts >= '2026-12-22 13:00:00+00'::timestamp with time zone)
                                                                                                  Filter: (((data_quality)::text = ANY ('{valid,recalibrated}'::text[])) AND (time_bucket('01:00:00'::interval, ts) >= (now() - '90 days'::interval)))
                                                                                                  Buffers: shared hit=3
                                                              ->  Subquery Scan on "*SELECT* 1"  (cost=0.00..9614.48 rows=162062 width=50) (actual time=0.008..26.656 rows=91835 loops=3)
                                                                    Buffers: shared hit=3132
                                                                    ->  Result  (cost=0.00..7993.86 rows=162062 width=54) (actual time=0.006..21.717 rows=91835 loops=3)
                                                                          Buffers: shared hit=3132
                                                                          ->  Parallel Custom Scan (ChunkAppend) on _materialized_hypertable_10  (cost=0.00..6373.24 rows=162062 width=50) (actual time=0.005..16.464 rows=91835 loops=3)
                                                                                Chunks excluded during startup: 0
                                                                                Buffers: shared hit=3132
                                                                                ->  Parallel Seq Scan on _hyper_10_114_chunk  (cost=0.00..3795.31 rows=96515 width=50) (actual time=0.011..11.093 rows=82038 loops=2)
                                                                                      Filter: ((bucket < '2026-12-22 13:00:00+00'::timestamp with time zone) AND (bucket >= (now() - '90 days'::interval)))
                                                                                      Buffers: shared hit=1865
                                                                                ->  Parallel Seq Scan on _hyper_10_115_chunk  (cost=0.00..2562.01 rows=65151 width=50) (actual time=0.005..4.929 rows=36919 loops=3)
                                                                                      Filter: ((bucket < '2026-12-22 13:00:00+00'::timestamp with time zone) AND (bucket >= (now() - '90 days'::interval)))
                                                                                      Buffers: shared hit=1259
                                                                                ->  Parallel Seq Scan on _hyper_10_116_chunk  (cost=0.00..15.92 rows=396 width=50) (actual time=0.004..0.227 rows=673 loops=1)
                                                                                      Filter: ((bucket < '2026-12-22 13:00:00+00'::timestamp with time zone) AND (bucket >= (now() - '90 days'::interval)))
                                                                                      Buffers: shared hit=8
                                                        ->  Hash  (cost=3.20..3.20 rows=120 width=20) (actual time=0.032..0.033 rows=120 loops=3)
                                                              Buckets: 1024  Batches: 1  Memory Usage: 15kB
                                                              Buffers: shared hit=6
                                                              ->  Seq Scan on sensor s  (cost=0.00..3.20 rows=120 width=20) (actual time=0.008..0.016 rows=120 loops=3)
                                                                    Buffers: shared hit=6
                                                  ->  Hash  (cost=11.80..11.80 rows=180 width=158) (actual time=0.012..0.012 rows=15 loops=3)
                                                        Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                        Buffers: shared hit=3
                                                        ->  Seq Scan on metric_type mt  (cost=0.00..11.80 rows=180 width=158) (actual time=0.006..0.007 rows=15 loops=3)
                                                              Buffers: shared hit=3
                                ->  Memoize  (cost=0.15..0.28 rows=1 width=80) (actual time=0.000..0.000 rows=1 loops=275505)
                                      Cache Key: s.sensor_type_id
                                      Cache Mode: logical
                                      Hits: 275500  Misses: 5  Evictions: 0  Overflows: 0  Memory Usage: 1kB
                                      Buffers: shared hit=10
                                      ->  Index Scan using sensor_type_pkey on sensor_type st  (cost=0.14..0.27 rows=1 width=80) (actual time=0.007..0.007 rows=1 loops=5)
                                            Index Cond: (sensor_type_id = s.sensor_type_id)
                                            Buffers: shared hit=10
                          ->  Memoize  (cost=0.15..0.28 rows=1 width=302) (actual time=0.000..0.000 rows=1 loops=275505)
                                Cache Key: s.district_id
                                Cache Mode: logical
                                Hits: 275499  Misses: 6  Evictions: 0  Overflows: 0  Memory Usage: 1kB
                                Buffers: shared hit=12
                                ->  Index Scan using district_pkey on district d  (cost=0.14..0.27 rows=1 width=302) (actual time=0.006..0.006 rows=1 loops=6)
                                      Index Cond: (district_id = s.district_id)
                                      Buffers: shared hit=12
Planning:
  Buffers: shared hit=91
Planning Time: 1.478 ms
Execution Time: 2705.085 ms
```
</details>

### I5 — Eco-mobility corridor prioritization

- **Baseline:** `>15000.00 (timeout) ms` (planning `0.00 ms`, shared hit `0`, read `0`)
- **Optimized:** `64.04 ms` (planning `6.37 ms`, shared hit `2,459,658`, read `0`)

<details><summary>Baseline EXPLAIN plan</summary>

```text
Statement timed out after 15000 ms (pathological sequential/nested-loop plan).
```
</details>

<details><summary>Optimized EXPLAIN plan</summary>

```text
Subquery Scan on v_i5_corridor_prioritization  (cost=7177.37..7227.37 rows=4000 width=772) (actual time=61.480..61.536 rows=306 loops=1)
  Buffers: shared hit=84365
  ->  Sort  (cost=7177.37..7187.37 rows=4000 width=804) (actual time=61.478..61.509 rows=306 loops=1)
        Sort Key: (dense_rank() OVER (?)), norm.corridor_code
        Sort Method: quicksort  Memory: 85kB
        Buffers: shared hit=84365
        CTE district_pollution
          ->  Subquery Scan on "*SELECT*"  (cost=3552.18..3553.26 rows=86 width=34) (actual time=47.408..47.416 rows=6 loops=1)
                Buffers: shared hit=84284
                ->  Sort  (cost=3552.18..3552.40 rows=86 width=565) (actual time=47.407..47.414 rows=6 loops=1)
                      Sort Key: (dense_rank() OVER (?)), agg_1.district_name
                      Sort Method: quicksort  Memory: 25kB
                      Buffers: shared hit=84284
                      ->  WindowAgg  (cost=3547.91..3549.42 rows=86 width=565) (actual time=47.393..47.403 rows=6 loops=1)
                            Buffers: shared hit=84284
                            ->  Sort  (cost=3547.91..3548.13 rows=86 width=316) (actual time=47.384..47.391 rows=6 loops=1)
                                  Sort Key: (COALESCE(agg_1.avg_aqi, agg_1.avg_pm25, '0'::numeric)) DESC
                                  Sort Method: quicksort  Memory: 25kB
                                  Buffers: shared hit=84284
                                  ->  Subquery Scan on agg_1  (cost=3540.85..3545.15 rows=86 width=316) (actual time=45.193..47.377 rows=6 loops=1)
                                        Buffers: shared hit=84284
                                        ->  GroupAggregate  (cost=3540.85..3544.29 rows=86 width=575) (actual time=45.192..47.375 rows=6 loops=1)
                                              Group Key: d.district_id
                                              Buffers: shared hit=84284
                                              ->  Sort  (cost=3540.85..3541.06 rows=86 width=409) (actual time=44.584..45.448 rows=24006 loops=1)
                                                    Sort Key: d.district_id
                                                    Sort Method: quicksort  Memory: 2425kB
                                                    Buffers: shared hit=84284
                                                    ->  Nested Loop  (cost=6.51..3538.09 rows=86 width=409) (actual time=0.172..40.573 rows=24006 loops=1)
                                                          Buffers: shared hit=84284
                                                          ->  Nested Loop  (cost=6.36..3534.05 rows=86 width=108) (actual time=0.163..34.675 rows=24006 loops=1)
                                                                Buffers: shared hit=84272
                                                                ->  Hash Join  (cost=6.21..3518.58 rows=95 width=12) (actual time=0.156..23.635 rows=24006 loops=1)
                                                                      Hash Cond: ("*SELECT* 1".sensor_id = s.sensor_id)
                                                                      Buffers: shared hit=36260
                                                                      ->  Append  (cost=0.31..3362.43 rows=39539 width=26) (actual time=0.105..19.411 rows=39679 loops=1)
                                                                            Buffers: shared hit=36256
                                                                            ->  Subquery Scan on "*SELECT* 1"  (cost=0.31..3124.81 rows=39525 width=26) (actual time=0.105..17.092 rows=39679 loops=1)
                                                                                  Buffers: shared hit=36244
                                                                                  ->  Result  (cost=0.31..2729.56 rows=39525 width=54) (actual time=0.104..15.078 rows=39679 loops=1)
                                                                                        Buffers: shared hit=36244
                                                                                        ->  Custom Scan (ChunkAppend) on _materialized_hypertable_10  (cost=0.31..2334.31 rows=39525 width=34) (actual time=0.103..12.790 rows=39679 loops=1)
                                                                                              Chunks excluded during startup: 2
                                                                                              Buffers: shared hit=36244
                                                                                              ->  Index Scan using _hyper_10_115_chunk__materialized_hypertable_10_bucket_idx on _hyper_10_115_chunk  (cost=0.30..2329.40 rows=39523 width=34) (actual time=0.103..11.031 rows=39679 loops=1)
                                                                                                    Index Cond: ((bucket < COALESCE(_timescaledb_functions.to_timestamp(_timescaledb_functions.cagg_watermark(10)), '-infinity'::timestamp with time zone)) AND (bucket >= (now() - '168:00:00'::interval)) AND (bucket <= now()))
                                                                                                    Buffers: shared hit=36244
                                                                            ->  Subquery Scan on "*SELECT* 2"  (cost=39.57..39.92 rows=14 width=26) (actual time=0.131..0.132 rows=0 loops=1)
                                                                                  Buffers: shared hit=12
                                                                                  ->  Finalize HashAggregate  (cost=39.57..39.78 rows=14 width=54) (actual time=0.130..0.131 rows=0 loops=1)
                                                                                        Group Key: (time_bucket('01:00:00'::interval, sensor_reading.ts)), sensor_reading.sensor_id, sensor_reading.metric_type_id
                                                                                        Batches: 1  Memory Usage: 24kB
                                                                                        Buffers: shared hit=12
                                                                                        ->  Custom Scan (ChunkAppend) on sensor_reading  (cost=0.29..37.61 rows=196 width=58) (actual time=0.129..0.130 rows=0 loops=1)
                                                                                              Chunks excluded during startup: 13
                                                                                              Buffers: shared hit=12
                                                                                              ->  Partial HashAggregate  (cost=2.54..2.72 rows=14 width=58) (actual time=0.128..0.129 rows=0 loops=1)
                                                                                                    Group Key: time_bucket('01:00:00'::interval, _hyper_6_21_chunk.ts), _hyper_6_21_chunk.sensor_id, _hyper_6_21_chunk.metric_type_id
                                                                                                    Batches: 1  Memory Usage: 24kB
                                                                                                    Buffers: shared hit=12
                                                                                                    ->  Index Scan using _hyper_6_21_chunk_sensor_reading_ts_idx on _hyper_6_21_chunk  (cost=0.29..2.53 rows=1 width=34) (actual time=0.126..0.126 rows=0 loops=1)
                                                                                                          Index Cond: (ts >= COALESCE(_timescaledb_functions.to_timestamp(_timescaledb_functions.cagg_watermark(10)), '-infinity'::timestamp with time zone))
                                                                                                          Filter: (((data_quality)::text = ANY ('{valid,recalibrated}'::text[])) AND (time_bucket('01:00:00'::interval, ts) <= now()) AND (time_bucket('01:00:00'::interval, ts) >= (now() - '168:00:00'::interval)))
                                                                                                          Buffers: shared hit=12
                                                                      ->  Hash  (cost=5.89..5.89 rows=1 width=18) (actual time=0.039..0.040 rows=24 loops=1)
                                                                            Buckets: 1024  Batches: 1  Memory Usage: 10kB
                                                                            Buffers: shared hit=4
                                                                            ->  Hash Join  (cost=2.38..5.89 rows=1 width=18) (actual time=0.024..0.036 rows=24 loops=1)
                                                                                  Hash Cond: (s.sensor_type_id = st.sensor_type_id)
                                                                                  Buffers: shared hit=4
                                                                                  ->  Seq Scan on sensor s  (cost=0.00..3.20 rows=120 width=20) (actual time=0.004..0.008 rows=120 loops=1)
                                                                                        Buffers: shared hit=2
                                                                                  ->  Hash  (cost=2.36..2.36 rows=1 width=2) (actual time=0.009..0.010 rows=1 loops=1)
                                                                                        Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                        Buffers: shared hit=2
                                                                                        ->  Index Scan using sensor_type_code_key on sensor_type st  (cost=0.14..2.36 rows=1 width=2) (actual time=0.006..0.006 rows=1 loops=1)
                                                                                              Index Cond: ((code)::text = 'air_quality'::text)
                                                                                              Buffers: shared hit=2
                                                                ->  Index Scan using metric_type_pkey on metric_type mt  (cost=0.14..0.16 rows=1 width=100) (actual time=0.000..0.000 rows=1 loops=24006)
                                                                      Index Cond: (metric_type_id = "*SELECT* 1".metric_type_id)
                                                                      Buffers: shared hit=48012
                                                          ->  Memoize  (cost=0.15..0.28 rows=1 width=303) (actual time=0.000..0.000 rows=1 loops=24006)
                                                                Cache Key: s.district_id
                                                                Cache Mode: logical
                                                                Hits: 24000  Misses: 6  Evictions: 0  Overflows: 0  Memory Usage: 1kB
                                                                Buffers: shared hit=12
                                                                ->  Index Scan using district_pkey on district d  (cost=0.14..0.27 rows=1 width=303) (actual time=0.001..0.001 rows=1 loops=6)
                                                                      Index Cond: (district_id = s.district_id)
                                                                      Buffers: shared hit=12
        CTE district_demand
          ->  GroupAggregate  (cost=107.49..117.51 rows=6 width=34) (actual time=0.539..0.614 rows=6 loops=1)
                Group Key: c.district_id
                Buffers: shared hit=18
                ->  Sort  (cost=107.49..109.96 rows=990 width=21) (actual time=0.519..0.545 rows=989 loops=1)
                      Sort Key: c.district_id, c.citizen_id
                      Sort Method: quicksort  Memory: 71kB
                      Buffers: shared hit=18
                      ->  Hash Left Join  (cost=32.26..58.23 rows=990 width=21) (actual time=0.105..0.324 rows=989 loops=1)
                            Hash Cond: (cmp.mobility_type_id = mt_1.mobility_type_id)
                            Buffers: shared hit=18
                            ->  Hash Right Join  (cost=17.09..40.41 rows=990 width=20) (actual time=0.090..0.237 rows=989 loops=1)
                                  Hash Cond: (cmp.citizen_id = c.citizen_id)
                                  Buffers: shared hit=17
                                  ->  Seq Scan on citizen_mobility_preference cmp  (cost=0.00..20.11 rows=1211 width=18) (actual time=0.003..0.043 rows=1211 loops=1)
                                        Buffers: shared hit=8
                                  ->  Hash  (cost=13.00..13.00 rows=327 width=18) (actual time=0.075..0.075 rows=327 loops=1)
                                        Buckets: 1024  Batches: 1  Memory Usage: 24kB
                                        Buffers: shared hit=9
                                        ->  Seq Scan on citizen c  (cost=0.00..13.00 rows=327 width=18) (actual time=0.006..0.037 rows=327 loops=1)
                                              Filter: data_consent
                                              Rows Removed by Filter: 73
                                              Buffers: shared hit=9
                            ->  Hash  (cost=12.30..12.30 rows=230 width=3) (actual time=0.006..0.006 rows=8 loops=1)
                                  Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                  Buffers: shared hit=1
                                  ->  Seq Scan on mobility_type mt_1  (cost=0.00..12.30 rows=230 width=3) (actual time=0.002..0.002 rows=8 loops=1)
                                        Buffers: shared hit=1
        ->  WindowAgg  (cost=3087.30..3267.30 rows=4000 width=804) (actual time=61.236..61.379 rows=306 loops=1)
              Buffers: shared hit=84365
              ->  Sort  (cost=3087.30..3097.30 rows=4000 width=764) (actual time=61.233..61.256 rows=306 loops=1)
                    Sort Key: ((((0.40 * norm.norm_pollution) + (0.35 * norm.norm_co2_efficiency)) + (0.25 * norm.norm_citizen_demand))) DESC
                    Sort Method: quicksort  Memory: 81kB
                    Buffers: shared hit=84365
                    ->  Subquery Scan on norm  (cost=2537.98..2847.98 rows=4000 width=764) (actual time=60.430..61.094 rows=306 loops=1)
                          Buffers: shared hit=84365
                          ->  WindowAgg  (cost=2537.98..2757.98 rows=4000 width=744) (actual time=60.428..60.959 rows=306 loops=1)
                                Buffers: shared hit=84365
                                ->  Sort  (cost=2537.98..2547.98 rows=4000 width=652) (actual time=60.404..60.425 rows=306 loops=1)
                                      Sort Key: (round(((COALESCE(po.pollution_metric, '0'::numeric) + COALESCE(pd.pollution_metric, '0'::numeric)) / 2.0), 2))
                                      Sort Method: quicksort  Memory: 77kB
                                      Buffers: shared hit=84365
                                      ->  WindowAgg  (cost=2158.66..2298.66 rows=4000 width=652) (actual time=60.243..60.324 rows=306 loops=1)
                                            Buffers: shared hit=84365
                                            ->  Sort  (cost=2158.66..2168.66 rows=4000 width=644) (actual time=60.223..60.244 rows=306 loops=1)
                                                  Sort Key: agg.avg_co2_saved_g_per_km, agg.total_co2_saved_kg
                                                  Sort Method: quicksort  Memory: 74kB
                                                  Buffers: shared hit=84365
                                                  ->  WindowAgg  (cost=1789.35..1919.35 rows=4000 width=644) (actual time=60.055..60.141 rows=306 loops=1)
                                                        Buffers: shared hit=84365
                                                        ->  Sort  (cost=1789.35..1799.35 rows=4000 width=636) (actual time=60.004..60.025 rows=306 loops=1)
                                                              Sort Key: (round(((COALESCE(dmo.low_carbon_prefs_per_citizen, '0'::numeric) + COALESCE(dmd.low_carbon_prefs_per_citizen, '0'::numeric)) / 2.0), 3))
                                                              Sort Method: quicksort  Memory: 72kB
                                                              Buffers: shared hit=84365
                                                              ->  Hash Left Join  (cost=1343.23..1550.03 rows=4000 width=636) (actual time=59.588..59.892 rows=306 loops=1)
                                                                    Hash Cond: (agg.destination_district_id = dmd.district_id)
                                                                    Buffers: shared hit=84365
                                                                    ->  Hash Left Join  (cost=1343.04..1473.64 rows=4000 width=670) (actual time=59.571..59.692 rows=306 loops=1)
                                                                          Hash Cond: (agg.origin_district_id = dmo.district_id)
                                                                          Buffers: shared hit=84365
                                                                          ->  Hash Left Join  (cost=1342.84..1457.24 rows=4000 width=640) (actual time=58.943..59.035 rows=306 loops=1)
                                                                                Hash Cond: (agg.destination_district_id = pd.district_id)
                                                                                Buffers: shared hit=84347
                                                                                ->  Hash Left Join  (cost=1340.05..1422.25 rows=4000 width=608) (actual time=58.923..58.986 rows=306 loops=1)
                                                                                      Hash Cond: (agg.origin_district_id = po.district_id)
                                                                                      Buffers: shared hit=84347
                                                                                      ->  Sort  (cost=1337.25..1347.25 rows=4000 width=1596) (actual time=11.489..11.508 rows=306 loops=1)
                                                                                            Sort Key: (dense_rank() OVER (?)), agg.corridor_code
                                                                                            Sort Method: quicksort  Memory: 74kB
                                                                                            Buffers: shared hit=63
                                                                                            ->  WindowAgg  (cost=1027.94..1097.94 rows=4000 width=1596) (actual time=11.274..11.389 rows=306 loops=1)
                                                                                                  Buffers: shared hit=63
                                                                                                  ->  Sort  (cost=1027.94..1037.94 rows=4000 width=576) (actual time=11.269..11.288 rows=306 loops=1)
                                                                                                        Sort Key: agg.total_co2_saved_kg DESC
                                                                                                        Sort Method: quicksort  Memory: 70kB
                                                                                                        Buffers: shared hit=63
                                                                                                        ->  Subquery Scan on agg  (cost=608.62..788.62 rows=4000 width=576) (actual time=10.924..11.146 rows=306 loops=1)
                                                                                                              Buffers: shared hit=63
                                                                                                              ->  HashAggregate  (cost=608.62..748.62 rows=4000 width=1588) (actual time=10.923..11.128 rows=306 loops=1)
                                                                                                                    Group Key: t.origin_station_id, orig.code, orig.name, orig.district_id, od.code, od.name, t.destination_station_id, dest.code, dest.name, dest.district_id, dd.code, dd.name, (((orig.code)::text || '->'::text) || (dest.code)::text), (((orig.name)::text || ' -> '::text) || (dest.name)::text)
                                                                                                                    Batches: 1  Memory Usage: 729kB
                                                                                                                    Buffers: shared hit=63
                                                                                                                    ->  Hash Join  (cost=138.38..368.62 rows=4000 width=1392) (actual time=0.250..6.154 rows=4000 loops=1)
                                                                                                                          Hash Cond: (t.baseline_factor_id = bf.factor_id)
                                                                                                                          Buffers: shared hit=63
                                                                                                                          ->  Hash Join  (cost=123.42..302.97 rows=4000 width=1318) (actual time=0.226..4.365 rows=4000 loops=1)
                                                                                                                                Hash Cond: (t.vehicle_factor_id = vf.factor_id)
                                                                                                                                Buffers: shared hit=62
                                                                                                                                ->  Hash Join  (cost=108.47..277.32 rows=4000 width=1308) (actual time=0.210..3.858 rows=4000 loops=1)
                                                                                                                                      Hash Cond: (dest.district_id = dd.district_id)
                                                                                                                                      Buffers: shared hit=61
                                                                                                                                      ->  Hash Join  (cost=93.97..252.10 rows=4000 width=1008) (actual time=0.171..3.087 rows=4000 loops=1)
                                                                                                                                            Hash Cond: (t.destination_station_id = dest.station_id)
                                                                                                                                            Buffers: shared hit=60
                                                                                                                                            ->  Hash Join  (cost=79.47..226.88 rows=4000 width=666) (actual time=0.142..2.621 rows=4000 loops=1)
                                                                                                                                                  Hash Cond: (orig.district_id = od.district_id)
                                                                                                                                                  Buffers: shared hit=59
                                                                                                                                                  ->  Hash Join  (cost=64.97..201.65 rows=4000 width=366) (actual time=0.119..2.191 rows=4000 loops=1)
                                                                                                                                                        Hash Cond: (t.origin_station_id = orig.station_id)
                                                                                                                                                        Buffers: shared hit=58
                                                                                                                                                        ->  Hash Join  (cost=50.47..176.43 rows=4000 width=24) (actual time=0.101..1.763 rows=4000 loops=1)
                                                                                                                                                              Hash Cond: (v.energy_type_id = et.energy_type_id)
                                                                                                                                                              Buffers: shared hit=57
                                                                                                                                                              ->  Hash Join  (cost=34.17..149.48 rows=4000 width=26) (actual time=0.088..1.357 rows=4000 loops=1)
                                                                                                                                                                    Hash Cond: (v.vehicle_type_id = vt.vehicle_type_id)
                                                                                                                                                                    Buffers: shared hit=56
                                                                                                                                                                    ->  Hash Join  (cost=19.00..123.61 rows=4000 width=28) (actual time=0.023..0.895 rows=4000 loops=1)
                                                                                                                                                                          Hash Cond: (t.vehicle_id = v.vehicle_id)
                                                                                                                                                                          Buffers: shared hit=55
                                                                                                                                                                          ->  Seq Scan on vehicle_trip t  (cost=0.00..94.00 rows=4000 width=40) (actual time=0.003..0.236 rows=4000 loops=1)
                                                                                                                                                                                Buffers: shared hit=54
                                                                                                                                                                          ->  Hash  (cost=14.00..14.00 rows=400 width=20) (actual time=0.009..0.009 rows=24 loops=1)
                                                                                                                                                                                Buckets: 1024  Batches: 1  Memory Usage: 10kB
                                                                                                                                                                                Buffers: shared hit=1
                                                                                                                                                                                ->  Seq Scan on autonomous_vehicle v  (cost=0.00..14.00 rows=400 width=20) (actual time=0.002..0.003 rows=24 loops=1)
                                                                                                                                                                                      Buffers: shared hit=1
                                                                                                                                                                    ->  Hash  (cost=12.30..12.30 rows=230 width=2) (actual time=0.006..0.007 rows=5 loops=1)
                                                                                                                                                                          Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                                                                                                          Buffers: shared hit=1
                                                                                                                                                                          ->  Seq Scan on vehicle_type vt  (cost=0.00..12.30 rows=230 width=2) (actual time=0.002..0.003 rows=5 loops=1)
                                                                                                                                                                                Buffers: shared hit=1
                                                                                                                                                              ->  Hash  (cost=12.80..12.80 rows=280 width=2) (actual time=0.005..0.006 rows=5 loops=1)
                                                                                                                                                                    Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                                                                                                    Buffers: shared hit=1
                                                                                                                                                                    ->  Seq Scan on energy_type et  (cost=0.00..12.80 rows=280 width=2) (actual time=0.002..0.002 rows=5 loops=1)
                                                                                                                                                                          Buffers: shared hit=1
                                                                                                                                                        ->  Hash  (cost=12.00..12.00 rows=200 width=346) (actual time=0.008..0.009 rows=18 loops=1)
                                                                                                                                                              Buckets: 1024  Batches: 1  Memory Usage: 10kB
                                                                                                                                                              Buffers: shared hit=1
                                                                                                                                                              ->  Seq Scan on urban_station orig  (cost=0.00..12.00 rows=200 width=346) (actual time=0.002..0.003 rows=18 loops=1)
                                                                                                                                                                    Buffers: shared hit=1
                                                                                                                                                  ->  Hash  (cost=12.00..12.00 rows=200 width=302) (actual time=0.007..0.007 rows=6 loops=1)
                                                                                                                                                        Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                                                                                        Buffers: shared hit=1
                                                                                                                                                        ->  Seq Scan on district od  (cost=0.00..12.00 rows=200 width=302) (actual time=0.001..0.002 rows=6 loops=1)
                                                                                                                                                              Buffers: shared hit=1
                                                                                                                                            ->  Hash  (cost=12.00..12.00 rows=200 width=346) (actual time=0.015..0.016 rows=18 loops=1)
                                                                                                                                                  Buckets: 1024  Batches: 1  Memory Usage: 10kB
                                                                                                                                                  Buffers: shared hit=1
                                                                                                                                                  ->  Seq Scan on urban_station dest  (cost=0.00..12.00 rows=200 width=346) (actual time=0.005..0.006 rows=18 loops=1)
                                                                                                                                                        Buffers: shared hit=1
                                                                                                                                      ->  Hash  (cost=12.00..12.00 rows=200 width=302) (actual time=0.026..0.027 rows=6 loops=1)
                                                                                                                                            Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                                                                            Buffers: shared hit=1
                                                                                                                                            ->  Seq Scan on district dd  (cost=0.00..12.00 rows=200 width=302) (actual time=0.002..0.020 rows=6 loops=1)
                                                                                                                                                  Buffers: shared hit=1
                                                                                                                                ->  Hash  (cost=12.20..12.20 rows=220 width=18) (actual time=0.005..0.005 rows=10 loops=1)
                                                                                                                                      Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                                                                      Buffers: shared hit=1
                                                                                                                                      ->  Seq Scan on emission_factor vf  (cost=0.00..12.20 rows=220 width=18) (actual time=0.001..0.001 rows=10 loops=1)
                                                                                                                                            Buffers: shared hit=1
                                                                                                                          ->  Hash  (cost=12.20..12.20 rows=220 width=18) (actual time=0.012..0.012 rows=10 loops=1)
                                                                                                                                Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                                                                Buffers: shared hit=1
                                                                                                                                ->  Seq Scan on emission_factor bf  (cost=0.00..12.20 rows=220 width=18) (actual time=0.006..0.007 rows=10 loops=1)
                                                                                                                                      Buffers: shared hit=1
                                                                                      ->  Hash  (cost=1.72..1.72 rows=86 width=34) (actual time=47.419..47.419 rows=6 loops=1)
                                                                                            Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                            Buffers: shared hit=84284
                                                                                            ->  CTE Scan on district_pollution po  (cost=0.00..1.72 rows=86 width=34) (actual time=47.410..47.412 rows=6 loops=1)
                                                                                                  Buffers: shared hit=84284
                                                                                ->  Hash  (cost=1.72..1.72 rows=86 width=34) (actual time=0.004..0.004 rows=6 loops=1)
                                                                                      Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                      ->  CTE Scan on district_pollution pd  (cost=0.00..1.72 rows=86 width=34) (actual time=0.000..0.001 rows=6 loops=1)
                                                                          ->  Hash  (cost=0.12..0.12 rows=6 width=34) (actual time=0.618..0.619 rows=6 loops=1)
                                                                                Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                Buffers: shared hit=18
                                                                                ->  CTE Scan on district_demand dmo  (cost=0.00..0.12 rows=6 width=34) (actual time=0.540..0.615 rows=6 loops=1)
                                                                                      Buffers: shared hit=18
                                                                    ->  Hash  (cost=0.12..0.12 rows=6 width=34) (actual time=0.004..0.005 rows=6 loops=1)
                                                                          Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                          ->  CTE Scan on district_demand dmd  (cost=0.00..0.12 rows=6 width=34) (actual time=0.000..0.001 rows=6 loops=1)
Planning:
  Buffers: shared hit=452
Planning Time: 6.372 ms
Execution Time: 64.037 ms
```
</details>

### I6 — Composite Neo-Sousse district sustainability index

- **Baseline:** `>15000.00 (timeout) ms` (planning `0.00 ms`, shared hit `0`, read `0`)
- **Optimized:** `79.26 ms` (planning `25.44 ms`, shared hit `2,631,253`, read `0`)

<details><summary>Baseline EXPLAIN plan</summary>

```text
Statement timed out after 15000 ms (pathological sequential/nested-loop plan).
```
</details>

<details><summary>Optimized EXPLAIN plan</summary>

```text
Subquery Scan on v_i6_district_sustainability_index  (cost=18499.59..18502.09 rows=200 width=695) (actual time=76.384..76.422 rows=6 loops=1)
  Buffers: shared hit=84476
  ->  Sort  (cost=18499.59..18500.09 rows=200 width=727) (actual time=76.382..76.419 rows=6 loops=1)
        Sort Key: (dense_rank() OVER (?)), scored.district_name
        Sort Method: quicksort  Memory: 25kB
        Buffers: shared hit=84476
        ->  WindowAgg  (cost=18482.95..18491.95 rows=200 width=727) (actual time=76.362..76.402 rows=6 loops=1)
              Buffers: shared hit=84476
              ->  Sort  (cost=18482.95..18483.45 rows=200 width=687) (actual time=76.359..76.396 rows=6 loops=1)
                    Sort Key: ((((((scored.air_quality_score + scored.sensor_uptime_score) + scored.predictive_maintenance_score) + scored.fleet_co2_score) + scored.citizen_engagement_score) / 5.0)) DESC
                    Sort Method: quicksort  Memory: 25kB
                    Buffers: shared hit=84476
                    ->  Subquery Scan on scored  (cost=18461.30..18475.30 rows=200 width=687) (actual time=76.332..76.381 rows=6 loops=1)
                          Buffers: shared hit=84476
                          ->  WindowAgg  (cost=18461.30..18472.80 rows=200 width=655) (actual time=76.329..76.376 rows=6 loops=1)
                                Buffers: shared hit=84476
                                ->  Sort  (cost=18461.30..18461.80 rows=200 width=527) (actual time=76.320..76.355 rows=6 loops=1)
                                      Sort Key: (COALESCE((COALESCE("*SELECT*".avg_aqi, "*SELECT*".avg_pm25, '0'::numeric)), '0'::numeric))
                                      Sort Method: quicksort  Memory: 25kB
                                      Buffers: shared hit=84476
                                      ->  WindowAgg  (cost=18450.16..18453.66 rows=200 width=527) (actual time=76.309..76.346 rows=6 loops=1)
                                            Buffers: shared hit=84476
                                            ->  Sort  (cost=18450.16..18450.66 rows=200 width=519) (actual time=76.307..76.342 rows=6 loops=1)
                                                  Sort Key: (COALESCE((COALESCE("*SELECT*_1".sla_availability_pct, '0'::numeric)), '0'::numeric))
                                                  Sort Method: quicksort  Memory: 25kB
                                                  Buffers: shared hit=84476
                                                  ->  WindowAgg  (cost=18439.02..18442.52 rows=200 width=519) (actual time=76.295..76.332 rows=6 loops=1)
                                                        Buffers: shared hit=84476
                                                        ->  Sort  (cost=18439.02..18439.52 rows=200 width=511) (actual time=76.293..76.328 rows=6 loops=1)
                                                              Sort Key: (COALESCE(m.predictive_share_pct, '0'::numeric))
                                                              Sort Method: quicksort  Memory: 25kB
                                                              Buffers: shared hit=84476
                                                              ->  WindowAgg  (cost=18427.87..18431.37 rows=200 width=511) (actual time=76.280..76.317 rows=6 loops=1)
                                                                    Buffers: shared hit=84476
                                                                    ->  Sort  (cost=18427.87..18428.37 rows=200 width=503) (actual time=76.277..76.313 rows=6 loops=1)
                                                                          Sort Key: (COALESCE(((COALESCE(sum(round(((t.distance_km * (bf.g_co2_per_km - vf.g_co2_per_km)) / 1000.0), 4)), '0'::numeric))::numeric(14,3)), '0'::numeric))
                                                                          Sort Method: quicksort  Memory: 25kB
                                                                          Buffers: shared hit=84476
                                                                          ->  WindowAgg  (cost=18416.73..18420.23 rows=200 width=503) (actual time=76.262..76.301 rows=6 loops=1)
                                                                                Buffers: shared hit=84476
                                                                                ->  Sort  (cost=18416.73..18417.23 rows=200 width=495) (actual time=76.250..76.285 rows=6 loops=1)
                                                                                      Sort Key: (COALESCE(c.avg_citizen_score, '0'::numeric))
                                                                                      Sort Method: quicksort  Memory: 25kB
                                                                                      Buffers: shared hit=84476
                                                                                      ->  Hash Left Join  (cost=4062.11..18409.08 rows=200 width=495) (actual time=72.175..76.272 rows=6 loops=1)
                                                                                            Hash Cond: (d.district_id = c.district_id)
                                                                                            Buffers: shared hit=84476
                                                                                            ->  Merge Left Join  (cost=3802.53..18148.97 rows=200 width=417) (actual time=70.100..74.187 rows=6 loops=1)
                                                                                                  Merge Cond: (d.district_id = d_4.district_id)
                                                                                                  Buffers: shared hit=84398
                                                                                                  ->  Merge Left Join  (cost=3664.01..3666.30 rows=200 width=399) (actual time=63.728..63.756 rows=6 loops=1)
                                                                                                        Merge Cond: (d.district_id = "*SELECT*".district_id)
                                                                                                        Buffers: shared hit=84333
                                                                                                        ->  Sort  (cost=108.04..108.54 rows=200 width=367) (actual time=0.562..0.574 rows=6 loops=1)
                                                                                                              Sort Key: d.district_id
                                                                                                              Sort Method: quicksort  Memory: 25kB
                                                                                                              Buffers: shared hit=49
                                                                                                              ->  Hash Left Join  (cost=96.83..100.40 rows=200 width=367) (actual time=0.549..0.564 rows=6 loops=1)
                                                                                                                    Hash Cond: (d.district_id = m.district_id)
                                                                                                                    Buffers: shared hit=49
                                                                                                                    ->  Hash Right Join  (cost=64.76..67.80 rows=200 width=335) (actual time=0.297..0.305 rows=6 loops=1)
                                                                                                                          Hash Cond: ("*SELECT*_1".district_id = d.district_id)
                                                                                                                          Buffers: shared hit=11
                                                                                                                          ->  Subquery Scan on "*SELECT*_1"  (cost=50.26..52.76 rows=200 width=34) (actual time=0.269..0.273 rows=6 loops=1)
                                                                                                                                Buffers: shared hit=10
                                                                                                                                ->  Sort  (cost=50.26..50.76 rows=200 width=453) (actual time=0.268..0.272 rows=6 loops=1)
                                                                                                                                      Sort Key: (round(((100.0 * COALESCE(du.active_hours, '0'::numeric)) / NULLIF(du.total_hours, '0'::numeric)), 2)) DESC NULLS LAST, d_1.name
                                                                                                                                      Sort Method: quicksort  Memory: 25kB
                                                                                                                                      Buffers: shared hit=10
                                                                                                                                      ->  Hash Left Join  (cost=28.08..42.62 rows=200 width=453) (actual time=0.250..0.258 rows=6 loops=1)
                                                                                                                                            Hash Cond: (d_1.district_id = du.district_id)
                                                                                                                                            Buffers: shared hit=10
                                                                                                                                            ->  Seq Scan on district d_1  (cost=0.00..12.00 rows=200 width=220) (actual time=0.000..0.001 rows=6 loops=1)
                                                                                                                                                  Buffers: shared hit=1
                                                                                                                                            ->  Hash  (cost=28.01..28.01 rows=6 width=66) (actual time=0.236..0.238 rows=6 loops=1)
                                                                                                                                                  Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                                                                                  Buffers: shared hit=9
                                                                                                                                                  ->  Subquery Scan on du  (cost=27.86..28.01 rows=6 width=66) (actual time=0.227..0.232 rows=6 loops=1)
                                                                                                                                                        Buffers: shared hit=9
                                                                                                                                                        ->  HashAggregate  (cost=27.86..27.95 rows=6 width=130) (actual time=0.227..0.230 rows=6 loops=1)
                                                                                                                                                              Group Key: s.district_id
                                                                                                                                                              Batches: 1  Memory Usage: 24kB
                                                                                                                                                              Buffers: shared hit=9
                                                                                                                                                              ->  Hash Join  (cost=5.20..24.15 rows=57 width=43) (actual time=0.057..0.131 rows=123 loops=1)
                                                                                                                                                                    Hash Cond: (h.sensor_id = s.sensor_id)
                                                                                                                                                                    Buffers: shared hit=9
                                                                                                                                                                    ->  Seq Scan on sensor_status_history h  (cost=0.00..18.50 rows=170 width=41) (actual time=0.007..0.066 rows=123 loops=1)
                                                                                                                                                                          Filter: ((started_at < now()) AND (COALESCE(ended_at, 'infinity'::timestamp with time zone) > (now() - '30 days'::interval)))
                                                                                                                                                                          Rows Removed by Filter: 388
                                                                                                                                                                          Buffers: shared hit=7
                                                                                                                                                                    ->  Hash  (cost=4.70..4.70 rows=40 width=34) (actual time=0.039..0.040 rows=120 loops=1)
                                                                                                                                                                          Buckets: 1024  Batches: 1  Memory Usage: 16kB
                                                                                                                                                                          Buffers: shared hit=2
                                                                                                                                                                          ->  Seq Scan on sensor s  (cost=0.00..4.70 rows=40 width=34) (actual time=0.004..0.021 rows=120 loops=1)
                                                                                                                                                                                Filter: ((installed_at < now()) AND (COALESCE(retired_at, 'infinity'::timestamp with time zone) > (now() - '30 days'::interval)))
                                                                                                                                                                                Buffers: shared hit=2
                                                                                                                          ->  Hash  (cost=12.00..12.00 rows=200 width=303) (actual time=0.014..0.015 rows=6 loops=1)
                                                                                                                                Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                                                                Buffers: shared hit=1
                                                                                                                                ->  Seq Scan on district d  (cost=0.00..12.00 rows=200 width=303) (actual time=0.008..0.008 rows=6 loops=1)
                                                                                                                                      Buffers: shared hit=1
                                                                                                                    ->  Hash  (cost=31.99..31.99 rows=6 width=34) (actual time=0.239..0.244 rows=6 loops=1)
                                                                                                                          Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                                                          Buffers: shared hit=38
                                                                                                                          ->  Subquery Scan on m  (cost=31.78..31.99 rows=6 width=34) (actual time=0.232..0.240 rows=6 loops=1)
                                                                                                                                Buffers: shared hit=38
                                                                                                                                ->  HashAggregate  (cost=31.78..31.93 rows=6 width=34) (actual time=0.231..0.238 rows=6 loops=1)
                                                                                                                                      Group Key: s_1.district_id
                                                                                                                                      Batches: 1  Memory Usage: 24kB
                                                                                                                                      Buffers: shared hit=38
                                                                                                                                      ->  Nested Loop  (cost=14.34..28.40 rows=169 width=1280) (actual time=0.133..0.216 rows=169 loops=1)
                                                                                                                                            Buffers: shared hit=38
                                                                                                                                            ->  Hash Join  (cost=14.19..22.76 rows=169 width=16) (actual time=0.116..0.156 rows=169 loops=1)
                                                                                                                                                  Hash Cond: (i.sensor_id = s_1.sensor_id)
                                                                                                                                                  Buffers: shared hit=28
                                                                                                                                                  ->  Seq Scan on intervention i  (cost=0.00..6.25 rows=169 width=46) (actual time=0.005..0.025 rows=169 loops=1)
                                                                                                                                                        Filter: ((status)::text <> 'cancelled'::text)
                                                                                                                                                        Rows Removed by Filter: 11
                                                                                                                                                        Buffers: shared hit=4
                                                                                                                                                  ->  Hash  (cost=12.69..12.69 rows=120 width=18) (actual time=0.102..0.104 rows=120 loops=1)
                                                                                                                                                        Buckets: 1024  Batches: 1  Memory Usage: 14kB
                                                                                                                                                        Buffers: shared hit=24
                                                                                                                                                        ->  Nested Loop  (cost=0.31..12.69 rows=120 width=18) (actual time=0.028..0.086 rows=120 loops=1)
                                                                                                                                                              Buffers: shared hit=24
                                                                                                                                                              ->  Nested Loop  (cost=0.15..7.82 rows=120 width=18) (actual time=0.017..0.049 rows=120 loops=1)
                                                                                                                                                                    Buffers: shared hit=12
                                                                                                                                                                    ->  Seq Scan on sensor s_1  (cost=0.00..3.20 rows=120 width=20) (actual time=0.001..0.006 rows=120 loops=1)
                                                                                                                                                                          Buffers: shared hit=2
                                                                                                                                                                    ->  Memoize  (cost=0.15..0.28 rows=1 width=2) (actual time=0.000..0.000 rows=1 loops=120)
                                                                                                                                                                          Cache Key: s_1.sensor_type_id
                                                                                                                                                                          Cache Mode: logical
                                                                                                                                                                          Hits: 115  Misses: 5  Evictions: 0  Overflows: 0  Memory Usage: 1kB
                                                                                                                                                                          Buffers: shared hit=10
                                                                                                                                                                          ->  Index Only Scan using sensor_type_pkey on sensor_type st  (cost=0.14..0.27 rows=1 width=2) (actual time=0.003..0.003 rows=1 loops=5)
                                                                                                                                                                                Index Cond: (sensor_type_id = s_1.sensor_type_id)
                                                                                                                                                                                Heap Fetches: 5
                                                                                                                                                                                Buffers: shared hit=10
                                                                                                                                                              ->  Memoize  (cost=0.15..0.28 rows=1 width=2) (actual time=0.000..0.000 rows=1 loops=120)
                                                                                                                                                                    Cache Key: s_1.district_id
                                                                                                                                                                    Cache Mode: logical
                                                                                                                                                                    Hits: 114  Misses: 6  Evictions: 0  Overflows: 0  Memory Usage: 1kB
                                                                                                                                                                    Buffers: shared hit=12
                                                                                                                                                                    ->  Index Only Scan using district_pkey on district d_2  (cost=0.14..0.27 rows=1 width=2) (actual time=0.002..0.002 rows=1 loops=6)
                                                                                                                                                                          Index Cond: (district_id = s_1.district_id)
                                                                                                                                                                          Heap Fetches: 6
                                                                                                                                                                          Buffers: shared hit=12
                                                                                                                                            ->  Memoize  (cost=0.15..0.25 rows=1 width=4) (actual time=0.000..0.000 rows=1 loops=169)
                                                                                                                                                  Cache Key: i.cost_ref_id
                                                                                                                                                  Cache Mode: logical
                                                                                                                                                  Hits: 164  Misses: 5  Evictions: 0  Overflows: 0  Memory Usage: 1kB
                                                                                                                                                  Buffers: shared hit=10
                                                                                                                                                  ->  Index Only Scan using maintenance_cost_ref_pkey on maintenance_cost_ref cr  (cost=0.14..0.24 rows=1 width=4) (actual time=0.003..0.003 rows=1 loops=5)
                                                                                                                                                        Index Cond: (cost_ref_id = i.cost_ref_id)
                                                                                                                                                        Heap Fetches: 5
                                                                                                                                                        Buffers: shared hit=10
                                                                                                        ->  Sort  (cost=3555.97..3556.18 rows=86 width=34) (actual time=63.161..63.172 rows=6 loops=1)
                                                                                                              Sort Key: "*SELECT*".district_id
                                                                                                              Sort Method: quicksort  Memory: 25kB
                                                                                                              Buffers: shared hit=84284
                                                                                                              ->  Subquery Scan on "*SELECT*"  (cost=3552.13..3553.20 rows=86 width=34) (actual time=63.154..63.164 rows=6 loops=1)
                                                                                                                    Buffers: shared hit=84284
                                                                                                                    ->  Sort  (cost=3552.13..3552.34 rows=86 width=565) (actual time=63.153..63.162 rows=6 loops=1)
                                                                                                                          Sort Key: (dense_rank() OVER (?)), agg.district_name
                                                                                                                          Sort Method: quicksort  Memory: 25kB
                                                                                                                          Buffers: shared hit=84284
                                                                                                                          ->  WindowAgg  (cost=3547.86..3549.37 rows=86 width=565) (actual time=63.138..63.152 rows=6 loops=1)
                                                                                                                                Buffers: shared hit=84284
                                                                                                                                ->  Sort  (cost=3547.86..3548.08 rows=86 width=316) (actual time=63.126..63.135 rows=6 loops=1)
                                                                                                                                      Sort Key: (COALESCE(agg.avg_aqi, agg.avg_pm25, '0'::numeric)) DESC
                                                                                                                                      Sort Method: quicksort  Memory: 25kB
                                                                                                                                      Buffers: shared hit=84284
                                                                                                                                      ->  Subquery Scan on agg  (cost=3540.80..3545.10 rows=86 width=316) (actual time=60.701..63.117 rows=6 loops=1)
                                                                                                                                            Buffers: shared hit=84284
                                                                                                                                            ->  GroupAggregate  (cost=3540.80..3544.24 rows=86 width=575) (actual time=60.699..63.113 rows=6 loops=1)
                                                                                                                                                  Group Key: d_3.district_id
                                                                                                                                                  Buffers: shared hit=84284
                                                                                                                                                  ->  Sort  (cost=3540.80..3541.01 rows=86 width=409) (actual time=60.121..61.030 rows=24006 loops=1)
                                                                                                                                                        Sort Key: d_3.district_id
                                                                                                                                                        Sort Method: quicksort  Memory: 2425kB
                                                                                                                                                        Buffers: shared hit=84284
                                                                                                                                                        ->  Nested Loop  (cost=6.51..3538.03 rows=86 width=409) (actual time=0.288..53.609 rows=24006 loops=1)
                                                                                                                                                              Buffers: shared hit=84284
                                                                                                                                                              ->  Nested Loop  (cost=6.36..3534.00 rows=86 width=108) (actual time=0.270..47.292 rows=24006 loops=1)
                                                                                                                                                                    Buffers: shared hit=84272
                                                                                                                                                                    ->  Hash Join  (cost=6.21..3518.53 rows=95 width=12) (actual time=0.253..33.649 rows=24006 loops=1)
                                                                                                                                                                          Hash Cond: ("*SELECT* 1".sensor_id = s_2.sensor_id)
                                                                                                                                                                          Buffers: shared hit=36260
                                                                                                                                                                          ->  Append  (cost=0.31..3362.38 rows=39538 width=26) (actual time=0.177..28.804 rows=39679 loops=1)
                                                                                                                                                                                Buffers: shared hit=36256
                                                                                                                                                                                ->  Subquery Scan on "*SELECT* 1"  (cost=0.31..3124.77 rows=39524 width=26) (actual time=0.175..25.817 rows=39679 loops=1)
                                                                                                                                                                                      Buffers: shared hit=36244
                                                                                                                                                                                      ->  Result  (cost=0.31..2729.53 rows=39524 width=54) (actual time=0.174..23.200 rows=39679 loops=1)
                                                                                                                                                                                            Buffers: shared hit=36244
                                                                                                                                                                                            ->  Custom Scan (ChunkAppend) on _materialized_hypertable_10  (cost=0.31..2334.29 rows=39524 width=34) (actual time=0.171..20.550 rows=39679 loops=1)
                                                                                                                                                                                                  Chunks excluded during startup: 2
                                                                                                                                                                                                  Buffers: shared hit=36244
                                                                                                                                                                                                  ->  Index Scan using _hyper_10_115_chunk__materialized_hypertable_10_bucket_idx on _hyper_10_115_chunk  (cost=0.30..2329.38 rows=39522 width=34) (actual time=0.169..18.459 rows=39679 loops=1)
                                                                                                                                                                                                        Index Cond: ((bucket < COALESCE(_timescaledb_functions.to_timestamp(_timescaledb_functions.cagg_watermark(10)), '-infinity'::timestamp with time zone)) AND (bucket >= (now() - '168:00:00'::interval)) AND (bucket <= now()))
                                                                                                                                                                                                        Buffers: shared hit=36244
                                                                                                                                                                                ->  Subquery Scan on "*SELECT* 2"  (cost=39.57..39.92 rows=14 width=26) (actual time=0.305..0.306 rows=0 loops=1)
                                                                                                                                                                                      Buffers: shared hit=12
                                                                                                                                                                                      ->  Finalize HashAggregate  (cost=39.57..39.78 rows=14 width=54) (actual time=0.304..0.305 rows=0 loops=1)
                                                                                                                                                                                            Group Key: (time_bucket('01:00:00'::interval, sensor_reading.ts)), sensor_reading.sensor_id, sensor_reading.metric_type_id
                                                                                                                                                                                            Batches: 1  Memory Usage: 24kB
                                                                                                                                                                                            Buffers: shared hit=12
                                                                                                                                                                                            ->  Custom Scan (ChunkAppend) on sensor_reading  (cost=0.29..37.61 rows=196 width=58) (actual time=0.302..0.303 rows=0 loops=1)
                                                                                                                                                                                                  Chunks excluded during startup: 13
                                                                                                                                                                                                  Buffers: shared hit=12
                                                                                                                                                                                                  ->  Partial HashAggregate  (cost=2.54..2.72 rows=14 width=58) (actual time=0.301..0.301 rows=0 loops=1)
                                                                                                                                                                                                        Group Key: time_bucket('01:00:00'::interval, _hyper_6_21_chunk.ts), _hyper_6_21_chunk.sensor_id, _hyper_6_21_chunk.metric_type_id
                                                                                                                                                                                                        Batches: 1  Memory Usage: 24kB
                                                                                                                                                                                                        Buffers: shared hit=12
                                                                                                                                                                                                        ->  Index Scan using _hyper_6_21_chunk_sensor_reading_ts_idx on _hyper_6_21_chunk  (cost=0.29..2.53 rows=1 width=34) (actual time=0.298..0.299 rows=0 loops=1)
                                                                                                                                                                                                              Index Cond: (ts >= COALESCE(_timescaledb_functions.to_timestamp(_timescaledb_functions.cagg_watermark(10)), '-infinity'::timestamp with time zone))
                                                                                                                                                                                                              Filter: (((data_quality)::text = ANY ('{valid,recalibrated}'::text[])) AND (time_bucket('01:00:00'::interval, ts) <= now()) AND (time_bucket('01:00:00'::interval, ts) >= (now() - '168:00:00'::interval)))
                                                                                                                                                                                                              Buffers: shared hit=12
                                                                                                                                                                          ->  Hash  (cost=5.89..5.89 rows=1 width=18) (actual time=0.063..0.064 rows=24 loops=1)
                                                                                                                                                                                Buckets: 1024  Batches: 1  Memory Usage: 10kB
                                                                                                                                                                                Buffers: shared hit=4
                                                                                                                                                                                ->  Hash Join  (cost=2.38..5.89 rows=1 width=18) (actual time=0.044..0.057 rows=24 loops=1)
                                                                                                                                                                                      Hash Cond: (s_2.sensor_type_id = st_1.sensor_type_id)
                                                                                                                                                                                      Buffers: shared hit=4
                                                                                                                                                                                      ->  Seq Scan on sensor s_2  (cost=0.00..3.20 rows=120 width=20) (actual time=0.005..0.010 rows=120 loops=1)
                                                                                                                                                                                            Buffers: shared hit=2
                                                                                                                                                                                      ->  Hash  (cost=2.36..2.36 rows=1 width=2) (actual time=0.015..0.016 rows=1 loops=1)
                                                                                                                                                                                            Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                                                                                                                            Buffers: shared hit=2
                                                                                                                                                                                            ->  Index Scan using sensor_type_code_key on sensor_type st_1  (cost=0.14..2.36 rows=1 width=2) (actual time=0.010..0.010 rows=1 loops=1)
                                                                                                                                                                                                  Index Cond: ((code)::text = 'air_quality'::text)
                                                                                                                                                                                                  Buffers: shared hit=2
                                                                                                                                                                    ->  Index Scan using metric_type_pkey on metric_type mt  (cost=0.14..0.16 rows=1 width=100) (actual time=0.000..0.000 rows=1 loops=24006)
                                                                                                                                                                          Index Cond: (metric_type_id = "*SELECT* 1".metric_type_id)
                                                                                                                                                                          Buffers: shared hit=48012
                                                                                                                                                              ->  Memoize  (cost=0.15..0.28 rows=1 width=303) (actual time=0.000..0.000 rows=1 loops=24006)
                                                                                                                                                                    Cache Key: s_2.district_id
                                                                                                                                                                    Cache Mode: logical
                                                                                                                                                                    Hits: 24000  Misses: 6  Evictions: 0  Overflows: 0  Memory Usage: 1kB
                                                                                                                                                                    Buffers: shared hit=12
                                                                                                                                                                    ->  Index Scan using district_pkey on district d_3  (cost=0.14..0.27 rows=1 width=303) (actual time=0.002..0.002 rows=1 loops=6)
                                                                                                                                                                          Index Cond: (district_id = s_2.district_id)
                                                                                                                                                                          Buffers: shared hit=12
                                                                                                  ->  GroupAggregate  (cost=138.52..14477.67 rows=200 width=20) (actual time=6.368..10.423 rows=6 loops=1)
                                                                                                        Group Key: d_4.district_id
                                                                                                        Buffers: shared hit=65
                                                                                                        ->  Nested Loop Left Join  (cost=138.52..14354.97 rows=7980 width=36) (actual time=0.235..7.336 rows=7566 loops=1)
                                                                                                              Join Filter: ((orig.district_id = d_4.district_id) OR (dest.district_id = d_4.district_id))
                                                                                                              Rows Removed by Join Filter: 16434
                                                                                                              Buffers: shared hit=65
                                                                                                              ->  Index Only Scan using district_pkey on district d_4  (cost=0.14..16.34 rows=200 width=2) (actual time=0.017..0.028 rows=6 loops=1)
                                                                                                                    Heap Fetches: 6
                                                                                                                    Buffers: shared hit=2
                                                                                                              ->  Materialize  (cost=138.38..348.62 rows=4000 width=38) (actual time=0.036..0.981 rows=4000 loops=6)
                                                                                                                    Buffers: shared hit=63
                                                                                                                    ->  Hash Join  (cost=138.38..328.62 rows=4000 width=38) (actual time=0.212..4.504 rows=4000 loops=1)
                                                                                                                          Hash Cond: (t.baseline_factor_id = bf.factor_id)
                                                                                                                          Buffers: shared hit=63
                                                                                                                          ->  Hash Join  (cost=123.42..302.97 rows=4000 width=28) (actual time=0.181..4.026 rows=4000 loops=1)
                                                                                                                                Hash Cond: (t.vehicle_factor_id = vf.factor_id)
                                                                                                                                Buffers: shared hit=62
                                                                                                                                ->  Hash Join  (cost=108.47..277.32 rows=4000 width=18) (actual time=0.161..3.532 rows=4000 loops=1)
                                                                                                                                      Hash Cond: (dest.district_id = dd.district_id)
                                                                                                                                      Buffers: shared hit=61
                                                                                                                                      ->  Hash Join  (cost=93.97..252.10 rows=4000 width=18) (actual time=0.139..3.057 rows=4000 loops=1)
                                                                                                                                            Hash Cond: (t.destination_station_id = dest.station_id)
                                                                                                                                            Buffers: shared hit=60
                                                                                                                                            ->  Hash Join  (cost=79.47..226.88 rows=4000 width=20) (actual time=0.108..2.619 rows=4000 loops=1)
                                                                                                                                                  Hash Cond: (orig.district_id = od.district_id)
                                                                                                                                                  Buffers: shared hit=59
                                                                                                                                                  ->  Hash Join  (cost=64.97..201.65 rows=4000 width=20) (actual time=0.090..2.232 rows=4000 loops=1)
                                                                                                                                                        Hash Cond: (t.origin_station_id = orig.station_id)
                                                                                                                                                        Buffers: shared hit=58
                                                                                                                                                        ->  Hash Join  (cost=50.47..176.43 rows=4000 width=22) (actual time=0.069..1.821 rows=4000 loops=1)
                                                                                                                                                              Hash Cond: (v.energy_type_id = et.energy_type_id)
                                                                                                                                                              Buffers: shared hit=57
                                                                                                                                                              ->  Hash Join  (cost=34.17..149.48 rows=4000 width=24) (actual time=0.044..1.303 rows=4000 loops=1)
                                                                                                                                                                    Hash Cond: (v.vehicle_type_id = vt.vehicle_type_id)
                                                                                                                                                                    Buffers: shared hit=56
                                                                                                                                                                    ->  Hash Join  (cost=19.00..123.61 rows=4000 width=26) (actual time=0.026..0.876 rows=4000 loops=1)
                                                                                                                                                                          Hash Cond: (t.vehicle_id = v.vehicle_id)
                                                                                                                                                                          Buffers: shared hit=55
                                                                                                                                                                          ->  Seq Scan on vehicle_trip t  (cost=0.00..94.00 rows=4000 width=38) (actual time=0.004..0.282 rows=4000 loops=1)
                                                                                                                                                                                Buffers: shared hit=54
                                                                                                                                                                          ->  Hash  (cost=14.00..14.00 rows=400 width=20) (actual time=0.010..0.010 rows=24 loops=1)
                                                                                                                                                                                Buckets: 1024  Batches: 1  Memory Usage: 10kB
                                                                                                                                                                                Buffers: shared hit=1
                                                                                                                                                                                ->  Seq Scan on autonomous_vehicle v  (cost=0.00..14.00 rows=400 width=20) (actual time=0.003..0.004 rows=24 loops=1)
                                                                                                                                                                                      Buffers: shared hit=1
                                                                                                                                                                    ->  Hash  (cost=12.30..12.30 rows=230 width=2) (actual time=0.006..0.006 rows=5 loops=1)
                                                                                                                                                                          Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                                                                                                          Buffers: shared hit=1
                                                                                                                                                                          ->  Seq Scan on vehicle_type vt  (cost=0.00..12.30 rows=230 width=2) (actual time=0.002..0.003 rows=5 loops=1)
                                                                                                                                                                                Buffers: shared hit=1
                                                                                                                                                              ->  Hash  (cost=12.80..12.80 rows=280 width=2) (actual time=0.007..0.008 rows=5 loops=1)
                                                                                                                                                                    Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                                                                                                    Buffers: shared hit=1
                                                                                                                                                                    ->  Seq Scan on energy_type et  (cost=0.00..12.80 rows=280 width=2) (actual time=0.002..0.003 rows=5 loops=1)
                                                                                                                                                                          Buffers: shared hit=1
                                                                                                                                                        ->  Hash  (cost=12.00..12.00 rows=200 width=6) (actual time=0.008..0.008 rows=18 loops=1)
                                                                                                                                                              Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                                                                                              Buffers: shared hit=1
                                                                                                                                                              ->  Seq Scan on urban_station orig  (cost=0.00..12.00 rows=200 width=6) (actual time=0.001..0.002 rows=18 loops=1)
                                                                                                                                                                    Buffers: shared hit=1
                                                                                                                                                  ->  Hash  (cost=12.00..12.00 rows=200 width=2) (actual time=0.006..0.007 rows=6 loops=1)
                                                                                                                                                        Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                                                                                        Buffers: shared hit=1
                                                                                                                                                        ->  Seq Scan on district od  (cost=0.00..12.00 rows=200 width=2) (actual time=0.001..0.001 rows=6 loops=1)
                                                                                                                                                              Buffers: shared hit=1
                                                                                                                                            ->  Hash  (cost=12.00..12.00 rows=200 width=6) (actual time=0.022..0.022 rows=18 loops=1)
                                                                                                                                                  Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                                                                                  Buffers: shared hit=1
                                                                                                                                                  ->  Seq Scan on urban_station dest  (cost=0.00..12.00 rows=200 width=6) (actual time=0.003..0.004 rows=18 loops=1)
                                                                                                                                                        Buffers: shared hit=1
                                                                                                                                      ->  Hash  (cost=12.00..12.00 rows=200 width=2) (actual time=0.007..0.007 rows=6 loops=1)
                                                                                                                                            Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                                                                            Buffers: shared hit=1
                                                                                                                                            ->  Seq Scan on district dd  (cost=0.00..12.00 rows=200 width=2) (actual time=0.002..0.002 rows=6 loops=1)
                                                                                                                                                  Buffers: shared hit=1
                                                                                                                                ->  Hash  (cost=12.20..12.20 rows=220 width=18) (actual time=0.007..0.007 rows=10 loops=1)
                                                                                                                                      Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                                                                      Buffers: shared hit=1
                                                                                                                                      ->  Seq Scan on emission_factor vf  (cost=0.00..12.20 rows=220 width=18) (actual time=0.001..0.002 rows=10 loops=1)
                                                                                                                                            Buffers: shared hit=1
                                                                                                                          ->  Hash  (cost=12.20..12.20 rows=220 width=18) (actual time=0.015..0.015 rows=10 loops=1)
                                                                                                                                Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                                                                Buffers: shared hit=1
                                                                                                                                ->  Seq Scan on emission_factor bf  (cost=0.00..12.20 rows=220 width=18) (actual time=0.006..0.007 rows=10 loops=1)
                                                                                                                                      Buffers: shared hit=1
                                                                                            ->  Hash  (cost=259.50..259.50 rows=6 width=66) (actual time=2.057..2.064 rows=6 loops=1)
                                                                                                  Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                                  Buffers: shared hit=78
                                                                                                  ->  Subquery Scan on c  (cost=259.32..259.50 rows=6 width=66) (actual time=2.048..2.059 rows=6 loops=1)
                                                                                                        Buffers: shared hit=78
                                                                                                        ->  HashAggregate  (cost=259.32..259.44 rows=6 width=66) (actual time=2.047..2.057 rows=6 loops=1)
                                                                                                              Group Key: c_1.district_id
                                                                                                              Batches: 1  Memory Usage: 24kB
                                                                                                              Buffers: shared hit=78
                                                                                                              ->  Hash Left Join  (cost=225.32..253.60 rows=327 width=472) (actual time=1.777..2.016 rows=327 loops=1)
                                                                                                                    Hash Cond: (c_1.citizen_id = pa.citizen_id)
                                                                                                                    Buffers: shared hit=78
                                                                                                                    ->  Hash Left Join  (cost=166.75..190.89 rows=327 width=42) (actual time=1.355..1.537 rows=327 loops=1)
                                                                                                                          Hash Cond: (c_1.citizen_id = ea.citizen_id)
                                                                                                                          Buffers: shared hit=69
                                                                                                                          ->  Hash Left Join  (cost=72.36..95.63 rows=327 width=22) (actual time=0.530..0.679 rows=327 loops=1)
                                                                                                                                Hash Cond: (c_1.citizen_id = ca_1.citizen_id)
                                                                                                                                Buffers: shared hit=34
                                                                                                                                ->  Nested Loop  (cost=0.15..22.55 rows=327 width=18) (actual time=0.039..0.150 rows=327 loops=1)
                                                                                                                                      Buffers: shared hit=21
                                                                                                                                      ->  Seq Scan on citizen c_1  (cost=0.00..13.00 rows=327 width=18) (actual time=0.008..0.044 rows=327 loops=1)
                                                                                                                                            Filter: data_consent
                                                                                                                                            Rows Removed by Filter: 73
                                                                                                                                            Buffers: shared hit=9
                                                                                                                                      ->  Memoize  (cost=0.15..0.21 rows=1 width=2) (actual time=0.000..0.000 rows=1 loops=327)
                                                                                                                                            Cache Key: c_1.district_id
                                                                                                                                            Cache Mode: logical
                                                                                                                                            Hits: 321  Misses: 6  Evictions: 0  Overflows: 0  Memory Usage: 1kB
                                                                                                                                            Buffers: shared hit=12
                                                                                                                                            ->  Index Only Scan using district_pkey on district d_5  (cost=0.14..0.20 rows=1 width=2) (actual time=0.005..0.005 rows=1 loops=6)
                                                                                                                                                  Index Cond: (district_id = c_1.district_id)
                                                                                                                                                  Heap Fetches: 6
                                                                                                                                                  Buffers: shared hit=12
                                                                                                                                ->  Hash  (cost=67.28..67.28 rows=394 width=20) (actual time=0.476..0.478 rows=394 loops=1)
                                                                                                                                      Buckets: 1024  Batches: 1  Memory Usage: 29kB
                                                                                                                                      Buffers: shared hit=13
                                                                                                                                      ->  Subquery Scan on ca_1  (cost=58.41..67.28 rows=394 width=20) (actual time=0.383..0.427 rows=394 loops=1)
                                                                                                                                            Buffers: shared hit=13
                                                                                                                                            ->  HashAggregate  (cost=58.41..63.34 rows=394 width=24) (actual time=0.382..0.406 rows=394 loops=1)
                                                                                                                                                  Group Key: cp.citizen_id
                                                                                                                                                  Batches: 1  Memory Usage: 61kB
                                                                                                                                                  Buffers: shared hit=13
                                                                                                                                                  ->  Hash Join  (cost=13.43..51.41 rows=1400 width=20) (actual time=0.037..0.231 rows=1400 loops=1)
                                                                                                                                                        Hash Cond: (cp.consultation_id = co.consultation_id)
                                                                                                                                                        Buffers: shared hit=13
                                                                                                                                                        ->  Index Only Scan using consultation_participation_citizen_id_consultation_id_key on consultation_participation cp  (cost=0.28..34.48 rows=1400 width=32) (actual time=0.015..0.093 rows=1400 loops=1)
                                                                                                                                                              Heap Fetches: 0
                                                                                                                                                              Buffers: shared hit=12
                                                                                                                                                        ->  Hash  (cost=11.40..11.40 rows=140 width=20) (actual time=0.009..0.010 rows=12 loops=1)
                                                                                                                                                              Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                                                                                              Buffers: shared hit=1
                                                                                                                                                              ->  Seq Scan on consultation co  (cost=0.00..11.40 rows=140 width=20) (actual time=0.003..0.004 rows=12 loops=1)
                                                                                                                                                                    Buffers: shared hit=1
                                                                                                                          ->  Hash  (cost=89.50..89.50 rows=391 width=36) (actual time=0.813..0.814 rows=391 loops=1)
                                                                                                                                Buckets: 1024  Batches: 1  Memory Usage: 31kB
                                                                                                                                Buffers: shared hit=35
                                                                                                                                ->  Subquery Scan on ea  (cost=78.75..89.50 rows=391 width=36) (actual time=0.648..0.744 rows=391 loops=1)
                                                                                                                                      Buffers: shared hit=35
                                                                                                                                      ->  HashAggregate  (cost=78.75..85.59 rows=391 width=40) (actual time=0.648..0.723 rows=391 loops=1)
                                                                                                                                            Group Key: ea_1.citizen_id
                                                                                                                                            Batches: 1  Memory Usage: 285kB
                                                                                                                                            Buffers: shared hit=35
                                                                                                                                            ->  Seq Scan on citizen_eco_action ea_1  (cost=0.00..60.00 rows=2500 width=26) (actual time=0.002..0.111 rows=2500 loops=1)
                                                                                                                                                  Buffers: shared hit=35
                                                                                                                    ->  Hash  (cost=53.57..53.57 rows=400 width=20) (actual time=0.404..0.406 rows=400 loops=1)
                                                                                                                          Buckets: 1024  Batches: 1  Memory Usage: 29kB
                                                                                                                          Buffers: shared hit=9
                                                                                                                          ->  Subquery Scan on pa  (cost=44.57..53.57 rows=400 width=20) (actual time=0.311..0.354 rows=400 loops=1)
                                                                                                                                Buffers: shared hit=9
                                                                                                                                ->  HashAggregate  (cost=44.57..49.57 rows=400 width=20) (actual time=0.311..0.334 rows=400 loops=1)
                                                                                                                                      Group Key: cmp.citizen_id
                                                                                                                                      Batches: 1  Memory Usage: 61kB
                                                                                                                                      Buffers: shared hit=9
                                                                                                                                      ->  Hash Join  (cost=15.18..38.52 rows=1211 width=17) (actual time=0.023..0.176 rows=1211 loops=1)
                                                                                                                                            Hash Cond: (cmp.mobility_type_id = mt_1.mobility_type_id)
                                                                                                                                            Buffers: shared hit=9
                                                                                                                                            ->  Seq Scan on citizen_mobility_preference cmp  (cost=0.00..20.11 rows=1211 width=18) (actual time=0.005..0.047 rows=1211 loops=1)
                                                                                                                                                  Buffers: shared hit=8
                                                                                                                                            ->  Hash  (cost=12.30..12.30 rows=230 width=3) (actual time=0.008..0.008 rows=8 loops=1)
                                                                                                                                                  Buckets: 1024  Batches: 1  Memory Usage: 9kB
                                                                                                                                                  Buffers: shared hit=1
                                                                                                                                                  ->  Seq Scan on mobility_type mt_1  (cost=0.00..12.30 rows=230 width=3) (actual time=0.003..0.004 rows=8 loops=1)
                                                                                                                                                        Buffers: shared hit=1
Planning:
  Buffers: shared hit=458
Planning Time: 25.442 ms
Execution Time: 79.257 ms
```
</details>

### TS-GPS — Vehicle telemetry slice (last 24h GPS pings)

- **Baseline:** `2.08 ms` (planning `0.13 ms`, shared hit `1,410`, read `0`)
- **Optimized:** `0.28 ms` (planning `0.32 ms`, shared hit `342`, read `0`)

<details><summary>Baseline EXPLAIN plan</summary>

```text
HashAggregate  (cost=1758.86..1759.16 rows=24 width=56) (actual time=2.061..2.068 rows=21 loops=1)
  Group Key: vehicle_id
  Batches: 1  Memory Usage: 32kB
  Buffers: shared hit=704
  ->  Seq Scan on vehicle_position_plain  (cost=0.00..1753.81 rows=674 width=22) (actual time=0.309..1.973 rows=682 loops=1)
        Filter: (ts >= (now() - '24:00:00'::interval))
        Rows Removed by Filter: 59307
        Buffers: shared hit=704
Planning:
  Buffers: shared hit=2
Planning Time: 0.133 ms
Execution Time: 2.085 ms
```
</details>

<details><summary>Optimized EXPLAIN plan</summary>

```text
Finalize HashAggregate  (cost=36.74..37.04 rows=24 width=56) (actual time=0.173..0.180 rows=21 loops=1)
  Group Key: vehicle_position.vehicle_id
  Batches: 1  Memory Usage: 32kB
  Buffers: shared hit=77
  ->  Custom Scan (ChunkAppend) on vehicle_position  (cost=0.28..36.26 rows=48 width=56) (actual time=0.073..0.149 rows=35 loops=1)
        Chunks excluded during startup: 0
        Buffers: shared hit=77
        ->  Partial HashAggregate  (cost=19.80..20.10 rows=24 width=56) (actual time=0.072..0.075 rows=16 loops=1)
              Group Key: _hyper_7_37_chunk.vehicle_id
              Batches: 1  Memory Usage: 24kB
              Buffers: shared hit=72
              ->  Index Scan using _hyper_7_37_chunk_idx_vehicle_position_ts on _hyper_7_37_chunk  (cost=0.28..17.64 rows=288 width=22) (actual time=0.010..0.041 rows=287 loops=1)
                    Index Cond: (ts >= (now() - '24:00:00'::interval))
                    Buffers: shared hit=72
        ->  Partial HashAggregate  (cost=15.86..16.16 rows=24 width=56) (actual time=0.069..0.072 rows=19 loops=1)
              Group Key: _hyper_7_112_chunk.vehicle_id
              Batches: 1  Memory Usage: 24kB
              Buffers: shared hit=5
              ->  Seq Scan on _hyper_7_112_chunk  (cost=0.00..12.90 rows=395 width=22) (actual time=0.003..0.031 rows=395 loops=1)
                    Filter: (ts >= (now() - '24:00:00'::interval))
                    Buffers: shared hit=5
Planning:
  Buffers: shared hit=34
Planning Time: 0.320 ms
Execution Time: 0.285 ms
```
</details>
