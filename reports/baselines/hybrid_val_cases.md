# RET-003 Hybrid validation 案例

比較同一批 89 題。Hybrid 使用 RRF k=60，每路最多取 10 份文件。
「—」代表該文件在前 10 名之外。

## 進步（6 例）

### `DEV_Q074`

Recall@10：0.0000 → 1.0000

| 相關 doc_id | BM25 | Dense | Hybrid |
|---|---:|---:|---:|
| `166bec2edca9f2d2710c9e24ed19c699d9ab54f60284765bb01dcc7760bb9477` | 3 | — | 3 |

### `DEV_Q082`

Recall@10：0.0000 → 1.0000

| 相關 doc_id | BM25 | Dense | Hybrid |
|---|---:|---:|---:|
| `a475a0a6faed4ed3dfac7cdb71c29f2bf338ab059e3450bb2f5cb62a271064f7` | 2 | — | 3 |

### `TRAIN_Q080`

Recall@10：0.0000 → 1.0000

| 相關 doc_id | BM25 | Dense | Hybrid |
|---|---:|---:|---:|
| `d113676522399623fdf0628f194318d78b7d083aebcbd4cbde12b03bbd42149f` | 1 | — | 7 |

### `TRAIN_Q276`

Recall@10：0.0000 → 1.0000

| 相關 doc_id | BM25 | Dense | Hybrid |
|---|---:|---:|---:|
| `34cb223148a25949363a8a88db70e1f64dc703abb21b216e108d93aad2047b7e` | 1 | — | 2 |

### `TRAIN_Q349`

Recall@10：0.0000 → 1.0000

| 相關 doc_id | BM25 | Dense | Hybrid |
|---|---:|---:|---:|
| `616a3f1499a73fc54b24983d6a433cfdcaa911a9fab5f6559fd8578d353d9006` | 1 | — | 5 |

### `TRAIN_Q582`

Recall@10：0.0000 → 1.0000

| 相關 doc_id | BM25 | Dense | Hybrid |
|---|---:|---:|---:|
| `f6cb348ffb512a3115b2cd993097a9136ea10c9b47322717cc4c3a5212466737` | 3 | — | 6 |

## 退步（1 例）

### `TRAIN_Q258`

Recall@10：1.0000 → 0.0000

| 相關 doc_id | BM25 | Dense | Hybrid |
|---|---:|---:|---:|
| `9c9a04242d733902a773637e1fdf25c52f82ac331dfda0bf52524656aeefb976` | — | 10 | — |

## 持平但名次改變（3 例）

### `TRAIN_Q500`

Recall@10：1.0000 → 1.0000

| 相關 doc_id | BM25 | Dense | Hybrid |
|---|---:|---:|---:|
| `6cc498bef2c4f7bf391bf7f04927c73f7aeaabcb79a826793b1cff55ec26ac83` | 2 | 9 | 2 |

### `TRAIN_Q136`

Recall@10：1.0000 → 1.0000

| 相關 doc_id | BM25 | Dense | Hybrid |
|---|---:|---:|---:|
| `78663ab76786bee8f2e853496ae30be2705d18af31e32962a71ebd75ea98f785` | 3 | 9 | 3 |

### `DEV_Q063`

Recall@10：1.0000 → 1.0000

| 相關 doc_id | BM25 | Dense | Hybrid |
|---|---:|---:|---:|
| `9c9a04242d733902a773637e1fdf25c52f82ac331dfda0bf52524656aeefb976` | — | 4 | 9 |

